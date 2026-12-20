#!/usr/bin/env python3
"""部署 SmolVLA 策略到真机 SO-101。

与 safe_deploy.py 的区别：SmolVLA 需要文字指令、输入键名会被自动重命名
（front/wrist → camera1/camera2），动作块是 50 步。

安全机制与 ACT 版一致：归位、单步限速、方块位置检查、录像。
"""
from __future__ import annotations

import argparse
import glob
import os
import time

import numpy as np
import pandas as pd
import torch

from lerobot.cameras.configs import Cv2Rotation
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.datasets.dataset_metadata import LeRobotDatasetMetadata
from lerobot.policies import make_pre_post_processors
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FPS = 30
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
# 训练数据首帧里方块中心的像素位置（由 so101_v3 统计得出）
TARGET_PX = (349.0, 109.0)
LIMIT = 165.0     # 单关节绝对上限（数据最大 146）
MAX_STEP = 12.0   # 单步最大跳变


def safety(action: np.ndarray, previous: np.ndarray, max_step: float) -> tuple[np.ndarray, str]:
    """限速 + 越界检查。返回 (动作, 停止原因)。"""
    if not np.all(np.isfinite(action)):
        return action, "动作出现 NaN/Inf"
    if np.any(np.abs(action) > LIMIT):
        return action, f"动作超出 ±{LIMIT:.0f}"
    clipped = previous + np.clip(action - previous, -max_step, max_step)
    return clipped, ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="Triz1/smolvla_so101_v3")
    ap.add_argument("--dataset", default="Triz1/so101_v3")
    ap.add_argument("--task", default="put the yellow cube into the box")
    ap.add_argument("--port", default="/dev/ttyACM1")
    ap.add_argument("--id", default="my_follower")
    ap.add_argument("--front", default=os.path.join(REPO_ROOT, "camera-front"))
    ap.add_argument("--wrist", default=os.path.join(REPO_ROOT, "camera-wrist"))
    ap.add_argument("--seconds", type=float, default=45.0)
    ap.add_argument("--video", default="")
    ap.add_argument("--home", action="store_true")
    ap.add_argument("--check-cube", action="store_true")
    ap.add_argument("--cube-max-offset", type=float, default=30.0)
    ap.add_argument("--max-step", type=float, default=MAX_STEP)
    ap.add_argument("--smoke-test", "--dry-run", dest="smoke_test", action="store_true",
                    help="加载策略并输出动作，不驱动机械臂（--dry-run 为兼容别名）")
    args = ap.parse_args()

    # ---- 策略 ----
    meta = LeRobotDatasetMetadata(args.dataset)
    policy = SmolVLAPolicy.from_pretrained(args.ckpt)
    policy.eval()
    cfg = policy.config
    preprocessor, postprocessor = make_pre_post_processors(policy_cfg=cfg, pretrained_path=args.ckpt)
    device = next(policy.parameters()).device
    print(f"策略: {cfg.type} | chunk {getattr(cfg,'chunk_size',None)} | 设备 {device}")

    # ---- 机器人 ----
    robot = SO101Follower(SO101FollowerConfig(
        port=args.port, id=args.id,
        cameras={
            "front": OpenCVCameraConfig(index_or_path=args.front, width=640, height=480, fps=FPS, fourcc="MJPG"),
            "wrist": OpenCVCameraConfig(index_or_path=args.wrist, width=640, height=480, fps=FPS,
                                        fourcc="MJPG", rotation=Cv2Rotation.ROTATE_180),
        }))
    robot.connect()
    policy.reset()
    preprocessor.reset()

    obs = robot.get_observation()
    previous = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
    print("当前姿态:", np.round(previous, 1).tolist())

    writer = None
    if args.video:
        import cv2
        writer = cv2.VideoWriter(args.video, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (640, 480))
        print(f"录像: {args.video}")

    # ---- 方块位置检查 ----
    if args.check_cube:
        import cv2
        bgr = cv2.cvtColor(obs["front"], cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        m = cv2.inRange(hsv, (20, 120, 140), (38, 255, 255))
        roi = np.zeros_like(m)
        roi[40:240, 150:520] = 255
        m = cv2.bitwise_and(m, roi)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        n, _, st, ct = cv2.connectedComponentsWithStats(m)
        best = None
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] < 200:
                continue
            if best is None or st[i, cv2.CC_STAT_AREA] > best[0]:
                best = (st[i, cv2.CC_STAT_AREA], ct[i])
        if best is None:
            print("⛔ 未检测到方块")
            robot.disconnect()
            return
        dx, dy = best[1][0] - TARGET_PX[0], best[1][1] - TARGET_PX[1]
        dist = (dx * dx + dy * dy) ** 0.5
        print(f"方块偏差 {dist:.0f} 像素 (dx={dx:+.0f}, dy={dy:+.0f})")
        if dist > args.cube_max_offset:
            print(f"⛔ 偏差 {dist:.0f} > {args.cube_max_offset:.0f}，跳过")
            robot.disconnect()
            return

    if args.smoke_test:
        if args.home:
            print("smoke test 模式不执行 --home，避免驱动机械臂")
        args.home = False

    # ---- 归位 ----
    if args.home:
        d = os.path.expanduser(f"~/.cache/huggingface/lerobot/{args.dataset}")
        frames = glob.glob(f"{d}/data/chunk-*/file-*.parquet")
        first = np.stack(pd.concat([pd.read_parquet(f) for f in frames]).query("frame_index == 0")["action"].values)
        target = np.median(first, axis=0)
        print("归位到:", np.round(target, 1).tolist())
        for _ in range(int(3 * FPS)):
            previous = previous + (target - previous) * 0.08
            robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, previous)})
            time.sleep(1.0 / FPS)
        time.sleep(0.5)
        obs = robot.get_observation()
        previous = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
        print("归位完成:", np.round(previous, 1).tolist())

    def build_batch(obs_now):
        frame = {
            "observation.state": np.array([obs_now[f"{n}.pos"] for n in JOINTS], dtype=np.float32),
            "observation.images.front": np.transpose(
                np.asarray(obs_now["front"]).astype(np.float32) / 255.0, (2, 0, 1)),
            "observation.images.wrist": np.transpose(
                np.asarray(obs_now["wrist"]).astype(np.float32) / 255.0, (2, 0, 1)),
            "task": args.task,
        }
        b = preprocessor(frame)
        out = {}
        for k, v in b.items():
            if isinstance(v, np.ndarray):
                v = torch.from_numpy(v)
            if torch.is_tensor(v):
                v = v.to(device)
                if v.ndim in (1, 3):
                    v = v.unsqueeze(0)
            out[k] = v
        return out

    # ---- 动作队列（零噪声 → 确定性轨迹）----
    queue: list[np.ndarray] = []
    zero_noise = True

    def next_chunk_action(batch_now):
        nonlocal queue
        if not queue:
            shape = (1, policy.config.chunk_size, policy.config.max_action_dim)
            noise = torch.zeros(shape, device=device) if zero_noise else None
            with torch.no_grad():
                ch = policy.predict_action_chunk(batch_now, noise=noise)
            acts = np.asarray(postprocessor(ch.cpu())).reshape(policy.config.chunk_size, -1)
            queue = [acts[i] for i in range(acts.shape[0])]
        return queue.pop(0)

    # ---- 主循环 ----
    t0 = time.perf_counter()
    frames = 0
    try:
        while time.perf_counter() - t0 < args.seconds:
            loop_start = time.perf_counter()
            obs = robot.get_observation()
            if writer is not None and isinstance(obs.get("front"), np.ndarray):
                import cv2
                writer.write(cv2.cvtColor(obs["front"], cv2.COLOR_RGB2BGR))

            batch = build_batch(obs)
            a = np.asarray(next_chunk_action(batch), dtype=np.float64).reshape(-1)

            a, reason = safety(a, previous, args.max_step)
            if reason:
                print(f"\n⛔ 安全停止: {reason}")
                break
            if frames % 30 == 0:
                print(f"  t={frames/FPS:4.1f}s  cmd lift={a[1]:7.1f} elbow={a[2]:6.1f} grip={a[5]:5.1f}"
                      f" | now lift={previous[1]:7.1f}")

            if not args.smoke_test:
                robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, a)})
            previous = a
            frames += 1
            time.sleep(max(0.0, 1.0 / FPS - (time.perf_counter() - loop_start)))
    except KeyboardInterrupt:
        print("\n中断")
    finally:
        print(f"共执行 {frames} 步")
        if writer is not None:
            writer.release()
            print(f"录像: {args.video}")
        robot.disconnect()


if __name__ == "__main__":
    main()
