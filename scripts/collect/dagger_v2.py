#!/usr/bin/env python3
"""DAgger 采集工具（重写版）

两种触发方式：
  --keys           用键盘（c=开始/结束纠错，q=退出）—— 需要交互式终端
  --signals DIR    用信号文件（DIR/toggle 出现=切换，DIR/quit 出现=退出）—— 用于自动化测试

流程：
  策略执行 → 检测到失败苗头 → 触发 → 主臂接管并录制 → 再次触发 → 保存为一条 episode → 自动归位 → 继续

每次纠错存成一个 episode，结构和训练数据集一致（用参考数据集的特征）。
"""
from __future__ import annotations

import argparse
import glob
import os
import select
import sys
import termios
import time
import tty

import numpy as np
import pandas as pd
import torch

from lerobot.cameras.configs import Cv2Rotation
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.datasets.dataset_metadata import LeRobotDatasetMetadata
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.policies import make_pre_post_processors
from lerobot.policies.act.modeling_act import ACTPolicy
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
from lerobot.teleoperators.so_leader import SO101Leader, SO101LeaderConfig
from lerobot.utils.constants import OBS_IMAGES

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FPS = 30
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
TASK = "Put the yellow cube into the subway box."


class TtyKeys:
    """cbreak 模式下同步读单个按键。"""

    def __init__(self) -> None:
        self.ok = sys.stdin.isatty()
        self.fd = sys.stdin.fileno() if self.ok else None

    def __enter__(self):
        if self.ok:
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
        return self

    def __exit__(self, *exc):
        if self.ok:
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def poll(self) -> str | None:
        if not self.ok:
            return None
        r, _, _ = select.select([self.fd], [], [], 0)
        if not r:
            return None
        try:
            return os.read(self.fd, 1).decode(errors="ignore")
        except OSError:
            return None


class Signals:
    """用文件当按钮，方便脚本化测试。"""

    def __init__(self, d: str) -> None:
        self.toggle = os.path.join(d, "toggle")
        self.quit = os.path.join(d, "quit")
        for f in (self.toggle, self.quit):
            if os.path.exists(f):
                os.remove(f)

    def poll(self) -> str | None:
        if os.path.exists(self.quit):
            return "q"
        if os.path.exists(self.toggle):
            os.remove(self.toggle)
            return "c"
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="outputs/train/v3_1640/checkpoints/047500/pretrained_model")
    ap.add_argument("--ref-dataset", default="Triz1/so101_v3")
    ap.add_argument("--out", default="Triz1/dagger_v2")
    ap.add_argument("--max-step", type=float, default=8.0)
    ap.add_argument("--keys", action="store_true")
    ap.add_argument("--signals", default="")
    ap.add_argument("--port", default="/dev/ttyACM1")
    ap.add_argument("--leader-port", default="/dev/ttyACM0")
    args = ap.parse_args()

    if not args.keys and not args.signals:
        print("需要 --keys 或 --signals DIR")
        return

    # ---- 策略 ----
    policy = ACTPolicy.from_pretrained(args.ckpt).eval().cuda()
    pre, post = make_pre_post_processors(policy_cfg=policy.config, pretrained_path=args.ckpt)
    policy.reset(); pre.reset()
    device = next(policy.parameters()).device

    # ---- 机器人 ----
    robot = SO101Follower(SO101FollowerConfig(
        port=args.port, id="my_follower",
        cameras={
            "front": OpenCVCameraConfig(index_or_path=f"{REPO_ROOT}/camera-front",
                                        width=640, height=480, fps=FPS, fourcc="MJPG"),
            "wrist": OpenCVCameraConfig(index_or_path=f"{REPO_ROOT}/camera-wrist",
                                        width=640, height=480, fps=FPS, fourcc="MJPG",
                                        rotation=Cv2Rotation.ROTATE_180),
        }))
    robot.connect()
    leader = SO101Leader(SO101LeaderConfig(port=args.leader_port, id="my_leader"))
    leader.connect()

    # ---- 数据集（结构照抄参考数据集）----
    ref = LeRobotDatasetMetadata(args.ref_dataset)
    stamp = time.strftime("%m%d_%H%M")
    out_id = f"{args.out}_{stamp}"
    root = os.path.expanduser(f"~/.cache/huggingface/lerobot/{out_id}")
    ds = LeRobotDataset.create(repo_id=out_id, fps=FPS, features=ref.features, root=root,
                               use_videos=True, image_writer_threads=2)
    print(f"输出数据集: {out_id}")

    # ---- 起始姿态 ----
    d = os.path.expanduser(f"~/.cache/huggingface/lerobot/{args.ref_dataset}")
    frames = glob.glob(f"{d}/data/chunk-*/file-*.parquet")
    first = np.stack(pd.concat([pd.read_parquet(f) for f in frames]).query("frame_index == 0")["action"].values)
    home = np.median(first, axis=0)
    print("起始姿态:", np.round(home, 1).tolist())

    obs = robot.get_observation()
    q = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)

    def go_home(duration: float = 2.0) -> None:
        nonlocal q, obs
        n = int(duration * FPS)
        print(f"  归位中（{n} 步）...", flush=True)
        for _i in range(n):
            q = q + (home - q) * 0.08
            robot.send_action({f"{nm}.pos": float(v) for nm, v in zip(JOINTS, q)})
            time.sleep(1.0 / FPS)
            if _i % 20 == 0:
                print(f"    {_i}/{n}", flush=True)
        time.sleep(0.3)
        obs = robot.get_observation()
        print("  归位完成", flush=True)

    def to_chw(img):
        a = np.asarray(img)
        if a.dtype != np.uint8:
            a = (np.clip(a, 0, 1) * 255).astype(np.uint8) if a.max() <= 1.0 else a.astype(np.uint8)
        return np.transpose(a.astype(np.float32) / 255.0, (2, 0, 1))

    chunk_queue: list[np.ndarray] = []

    def policy_action(o) -> np.ndarray:
        """自管动作队列：队列空时算一个 chunk，之后逐步取用（避免每步重规划抖动）。"""
        frame = {"observation.images.front": to_chw(o["front"]),
                 "observation.images.wrist": to_chw(o["wrist"]),
                 "observation.state": np.array([o[f"{n}.pos"] for n in JOINTS], dtype=np.float32)}
        b = pre(frame)
        out = {}
        for k, v in b.items():
            if torch.is_tensor(v):
                v = v.to(device).unsqueeze(0) if v.ndim in (1, 3) else v.to(device)
            out[k] = v
        out[OBS_IMAGES] = [out["observation.images.front"], out["observation.images.wrist"]]
        if not chunk_queue:
            with torch.no_grad():
                ch = policy.model(out)[0]
            acts = np.asarray(post(ch.cpu())).reshape(-1, 6)
            chunk_queue.extend([acts[i] for i in range(acts.shape[0])])
        return chunk_queue.pop(0)

    def record(o, act) -> None:
        img_f = np.asarray(o["front"]); img_w = np.asarray(o["wrist"])
        if img_f.dtype != np.uint8:
            img_f = (img_f * 255).astype(np.uint8) if img_f.max() <= 1.0 else img_f.astype(np.uint8)
        if img_w.dtype != np.uint8:
            img_w = (img_w * 255).astype(np.uint8) if img_w.max() <= 1.0 else img_w.astype(np.uint8)
        ds.add_frame({
            "task": TASK,
            "action": np.asarray(act, dtype=np.float32),
            "observation.state": np.array([o[f"{n}.pos"] for n in JOINTS], dtype=np.float32),
            "observation.images.front": img_f,
            "observation.images.wrist": img_w,
        })

    keys = TtyKeys() if args.keys else None
    sigs = Signals(args.signals) if args.signals else None
    reader = keys if keys else sigs

    state = "POLICY"      # POLICY / SYNCED / CORRECTING
    hold_target = None
    saved = 0
    frames = 0
    print("就绪。策略开始运行。", flush=True)

    ctx = keys if keys else _Null()
    with ctx:
        try:
            go_home()
            while True:
                k = reader.poll() if reader else None
                if k == "q":
                    break

                if k == "c":
                    if state == "POLICY":
                        # 阶段 1：把主臂对齐到从臂当前姿态（从臂不动）
                        obs_now = robot.get_observation()
                        q_f = np.array([obs_now[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
                        hold_target = q_f.copy()      # 锁定保持目标（不随观测漂移）
                        cur_l = leader.get_action()
                        q_l = np.array([cur_l[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
                        print(f"  主臂对齐从臂（差 {np.abs(q_l-q_f).max():.1f}°）...", flush=True)
                        for i in range(40):
                            q_l = q_l + (q_f - q_l) * 0.15
                            leader.send_feedback({f"{n}.pos": float(v) for n, v in zip(JOINTS, q_l)})
                            # 同时保持从臂，避免对齐期间下垂
                            robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, hold_target)})
                            time.sleep(1.0 / FPS)
                        state = "SYNCED"
                        chunk_queue.clear()
                        print("▶ 已对齐。按 s 开始遥操作录制（再按 c 结束并保存）", flush=True)
                    elif state == "SYNCED":
                        # 取消对齐：交还策略
                        state = "POLICY"
                        print("  ↩ 已取消，控制权交还策略", flush=True)
                    else:  # CORRECTING → 结束
                        state = "POLICY"
                        leader.enable_torque()
                        ds.save_episode()
                        saved += 1
                        print(f"✔ 已保存第 {saved} 条（本段 {frames} 帧）", flush=True)
                        frames = 0
                        chunk_queue.clear()
                        policy.reset(); pre.reset()
                        print("  控制权已交还策略（从当前姿态继续）", flush=True)
                    continue

                if k == "h":
                    if state == "POLICY":
                        print("  手动归位…", flush=True)
                        go_home(); policy.reset(); pre.reset()
                    else:
                        print("  （纠错状态中不能归位）", flush=True)
                    continue

                if k == "s":
                    if state == "SYNCED":
                        state = "CORRECTING"
                        leader.disable_torque()      # 松开主臂，允许手拖
                        frames = 0
                        print("▶ 遥操作录制中…（按 c 结束）", flush=True)
                    elif state == "POLICY":
                        print("  （先按 c 对齐主臂）", flush=True)
                    continue

                obs = robot.get_observation()
                if state == "SYNCED":
                    # 等待操作者按 s：保持按下 c 时锁定的姿态（不跟随观测漂移）
                    robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, hold_target)})
                elif state == "CORRECTING":
                    act = leader.get_action()
                    vals = np.array([act[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
                    record(obs, vals)
                    frames += 1
                    robot.send_action(act)
                else:
                    vals = policy_action(obs)
                    cur = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
                    vals = cur + np.clip(vals - cur, -args.max_step, args.max_step)
                    robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, vals)})
                    frames += 1
                    if frames % 30 == 0:
                        print(f"  t={frames/FPS:5.1f}s cmd lift={vals[1]:7.1f} grip={vals[5]:5.1f} "
                              f"| now lift={cur[1]:7.1f}", flush=True)
                time.sleep(1.0 / FPS)
        except KeyboardInterrupt:
            print("\n中断", flush=True)
        finally:
            if state == "CORRECTING":
                try:
                    ds.save_episode()
                    saved += 1
                    print(f"✔ 退出时保存了进行中的一段", flush=True)
                except Exception as e:
                    print(f"⚠️ 保存失败: {e}")
            print(f"共保存 {saved} 条", flush=True)
            leader.disconnect()
            robot.disconnect()


class _Null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


if __name__ == "__main__":
    main()
