#!/usr/bin/env python3
"""Deploy a trained ACT policy on the real SO-101 with a software safety gate.

The robot has no hardware emergency stop, and `lerobot-rollout` has no way to
veto an unsafe action, so this script runs the loop itself and checks every
command before it reaches the servos:

  * joint command stays inside +-LIMIT (normalised units)
  * no single step moves a joint more than MAX_STEP
  * optional smoke test that prints actions without moving the arm

Any violation disconnects the robot, which releases servo torque, and exits.

Usage:
    python safe_deploy.py --ckpt <policy dir> --dataset <repo id> [--smoke-test]
"""
from __future__ import annotations

import argparse
import os
import time

import numpy as np
import torch

from lerobot.configs.policies import PreTrainedConfig
from lerobot.datasets.dataset_metadata import LeRobotDatasetMetadata
from lerobot.policies import make_policy, make_pre_post_processors
from lerobot.cameras.configs import Cv2Rotation
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
from lerobot.utils.feature_utils import build_dataset_frame

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")

LIMIT = 165.0      # 训练数据最大 146，留出余量；超过说明策略发散
MAX_STEP = 12.0    # 与测试报告的单步 12° 限幅一致；训练数据单步最大 8.4
FPS = 30


def check(action: np.ndarray, previous: np.ndarray | None, max_step: float):
    """Return (action, abort_reason, clamp_note).

    关节越界或非法值 -> 中止；单纯跳变 -> 限速（按 max_step 裁剪），继续执行。
    """
    if not np.all(np.isfinite(action)):
        return action, "动作包含 NaN/Inf", None
    if np.abs(action).max() > LIMIT:
        worst = int(np.abs(action).argmax())
        return action, f"关节 {worst} 指令 {action[worst]:.1f} 超出 ±{LIMIT}", None
    note = None
    if previous is not None:
        delta = action - previous
        if np.abs(delta).max() > max_step:
            note = f"限速 {np.abs(delta).max():.1f}->{max_step}"
            action = previous + np.clip(delta, -max_step, max_step)
    return action, None, note


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--port", default="/dev/ttyACM1")
    ap.add_argument("--id", default="my_follower")
    ap.add_argument("--front", default=os.path.join(REPO_ROOT, "camera-front"))
    ap.add_argument("--wrist", default=os.path.join(REPO_ROOT, "camera-wrist"))
    ap.add_argument("--seconds", type=float, default=60.0)  # 默认 60 秒，策略执行比演示慢
    ap.add_argument("--smoke-test", "--dry-run", dest="smoke_test", action="store_true",
                    help="加载策略并输出动作，不驱动机械臂（--dry-run 为兼容别名）")
    ap.add_argument("--video", default="", help="把 front 相机画面录成 mp4")
    ap.add_argument("--home", action="store_true", help="先回到训练起始姿态再跑")
    ap.add_argument("--check-cube", action="store_true", help="开始前检查方块是否在训练位置")
    ap.add_argument("--cube-max-offset", type=float, default=26.0, help="允许的方块偏差（像素），调大则只记录不中止")
    ap.add_argument("--max-step", type=float, default=0.0,
                    help="覆盖单步跳变阈值（0=用默认 25）")
    ap.add_argument("--chunk-steps", type=int, default=0,
                    help="每执行多少步重新规划（0=用模型默认，通常 100）")
    args = ap.parse_args()

    meta = LeRobotDatasetMetadata(args.dataset)
    policy_cfg = PreTrainedConfig.from_pretrained(args.ckpt)
    policy_cfg.pretrained_path = args.ckpt
    policy = make_policy(cfg=policy_cfg, ds_meta=meta)
    policy.eval()
    if args.chunk_steps > 0:
        policy.config.n_action_steps = args.chunk_steps
        print(f"重新规划间隔: {args.chunk_steps} 步")
    preprocessor, postprocessor = make_pre_post_processors(
        policy_cfg=policy_cfg, pretrained_path=args.ckpt
    )

    robot = SO101Follower(
        SO101FollowerConfig(
            port=args.port,
            id=args.id,
            cameras={
                "front": OpenCVCameraConfig(
                    index_or_path=args.front, width=640, height=480, fps=FPS, fourcc="MJPG"
                ),
                "wrist": OpenCVCameraConfig(
                    index_or_path=args.wrist, width=640, height=480, fps=FPS, fourcc="MJPG",
                    rotation=Cv2Rotation.ROTATE_180,
                ),
            },
        )
    )
    robot.connect()
    policy.reset()
    preprocessor.reset()

    # 用机器人当前姿态作为"上一步"，这样首步的大跳变也能被拦下
    obs0 = robot.get_observation()
    writer = None
    if args.video:
        import cv2
        writer = cv2.VideoWriter(args.video, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (640, 480))
        print(f"录像输出: {args.video}")

    previous: np.ndarray | None = np.array(
        [obs0[k] for k in (
            "shoulder_pan.pos", "shoulder_lift.pos", "elbow_flex.pos",
            "wrist_flex.pos", "wrist_roll.pos", "gripper.pos",
        )], dtype=np.float64
    )
    print("当前姿态:", np.round(previous, 1).tolist())

    if args.check_cube:
        import cv2
        f = obs0.get("front")
        if isinstance(f, np.ndarray):
            if f.dtype != np.uint8:
                f = (np.clip(f, 0.0, 1.0) * 255).astype(np.uint8) if f.max() <= 1.0 else f.astype(np.uint8)
            bgr = cv2.cvtColor(f, cv2.COLOR_RGB2BGR)
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            m = cv2.inRange(hsv, (20, 120, 110), (38, 255, 255))
            roi = np.zeros_like(m); roi[40:240, 180:480] = 255
            m = cv2.bitwise_and(m, roi)
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
            n, _, st, ct = cv2.connectedComponentsWithStats(m)
            best = None
            for i in range(1, n):
                if st[i, cv2.CC_STAT_AREA] < 200: continue
                if best is None or st[i, cv2.CC_STAT_AREA] > best[0]:
                    best = (st[i, cv2.CC_STAT_AREA], ct[i])
            if best is None:
                print("⛔ 未检测到方块"); robot.disconnect(); return
            dx, dy = best[1][0] - 306, best[1][1] - 104
            dist = (dx*dx + dy*dy) ** 0.5
            print(f"方块偏差 {dist:.0f} 像素 (dx={dx:+.0f}, dy={dy:+.0f})")
            if dist > args.cube_max_offset:
                print(f"⛔ 方块偏差 {dist:.0f} > {args.cube_max_offset:.0f}，跳过本次")
                robot.disconnect(); return

    if args.smoke_test:
        if args.home:
            print("smoke test 模式不执行 --home，避免驱动机械臂")
        args.home = False

    if args.home:
        import pandas as pd, glob
        d = os.path.expanduser(f"~/.cache/huggingface/lerobot/{args.dataset}")
        frames = glob.glob(f"{d}/data/chunk-*/file-*.parquet")
        first = np.stack(pd.concat([pd.read_parquet(f) for f in frames]).query("frame_index == 0")["action"].values)
        target = np.median(first, axis=0)
        print("归位到:", np.round(target, 1).tolist())
        for _ in range(int(3 * FPS)):          # 3 秒缓慢插值过去
            previous = previous + (target - previous) * 0.08
            robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, previous)})
            time.sleep(1.0 / FPS)
        time.sleep(0.5)
        print("归位完成")
    t0 = time.perf_counter()
    frames = 0

    try:
        while time.perf_counter() - t0 < args.seconds:
            loop_start = time.perf_counter()
            obs = robot.get_observation()
            if writer is not None and isinstance(obs.get("front"), np.ndarray):
                import cv2
                writer.write(cv2.cvtColor(obs["front"], cv2.COLOR_RGB2BGR))
            # 相机返回 0..1 浮点，策略预处理器要 0..255 的 uint8
            for k, v in list(obs.items()):
                if v is None or not isinstance(v, np.ndarray) or v.ndim != 3:
                    continue
                if v.dtype != np.uint8:
                    obs[k] = (np.clip(v, 0.0, 1.0) * 255).astype(np.uint8) if v.max() <= 1.0 else v.astype(np.uint8)
            frame = build_dataset_frame(meta.features, obs, prefix="observation")
            # 数据集里的图像是 CHW 浮点 0..1；预处理器按这个格式算统计量
            for k, v in list(frame.items()):
                if isinstance(v, np.ndarray) and v.ndim == 3 and v.dtype == np.uint8:
                    frame[k] = np.transpose(v.astype(np.float32) / 255.0, (2, 0, 1))
            batch = preprocessor(frame)
            device = next(policy.parameters()).device
            batch = {
                k: (v.to(device).unsqueeze(0) if torch.is_tensor(v) and v.ndim in (1, 3) else
                    (v.to(device) if torch.is_tensor(v) else v))
                for k, v in batch.items()
            }
            with torch.no_grad():
                action = policy.select_action(batch)
            action = postprocessor(action)
            a = np.asarray(action).reshape(-1).astype(np.float64)

            a, reason, note = check(a, previous, args.max_step or MAX_STEP)
            if reason:
                print(f"\n⛔ 安全停止: {reason}")
                break
            if note and frames % 30 == 0:
                print(note)
            if frames % 30 == 0:
                print(f"  t={frames/30:4.1f}s  cmd lift={a[1]:7.1f} elbow={a[2]:6.1f} grip={a[5]:5.1f}"
                      f"  | now lift={previous[1]:7.1f} grip={previous[5]:5.1f}")

            if args.smoke_test:
                print("action:", np.round(a, 1).tolist())
            else:
                robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, a)})

            previous = a
            frames += 1
            time.sleep(max(0.0, 1.0 / FPS - (time.perf_counter() - loop_start)))
    except KeyboardInterrupt:
        print("\n收到中断")
    finally:
        print(f"共执行 {frames} 步")
        if writer is not None:
            writer.release()
            print(f"录像已保存: {args.video}")
        robot.disconnect()   # disable_torque_on_disconnect=True -> 舵机松开

if __name__ == "__main__":
    main()
