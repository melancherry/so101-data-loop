#!/usr/bin/env python3
"""量化策略行为：接近成功率 / 夹取发起率。

判据（全部来自腕部相机 + 夹爪指令）：
    接近成功  = 任一步腕部画面里方块面积 >= NEAR_AREA（说明手到了方块跟前）
    夹取发起  = 在"接近"状态下出现过 grip < CLOSE_GRIP（说明在方块附近闭合了）
"""
from __future__ import annotations

import argparse
import os
import time

import cv2
import numpy as np
import torch

from lerobot.cameras.configs import Cv2Rotation
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.datasets.dataset_metadata import LeRobotDatasetMetadata
from lerobot.policies import make_pre_post_processors
from lerobot.policies.act.modeling_act import ACTPolicy
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
from lerobot.utils.constants import OBS_IMAGES

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FPS = 30
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
NEAR_AREA = 3500.0     # 方块在腕部画面里的面积阈值（越大越近）
CLOSE_GRIP = 12.0      # 认为夹爪闭合的阈值


def cube_wrist(img_rgb):
    hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV)
    m = cv2.inRange(hsv, (20, 110, 130), (38, 255, 255))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, _, st, ct = cv2.connectedComponentsWithStats(m)
    best = None
    for i in range(1, n):
        a = int(st[i, cv2.CC_STAT_AREA])
        if a < 300:
            continue
        if best is None or a > best[0]:
            best = (a, ct[i])
    return None if best is None else (float(best[1][0]), float(best[1][1]), float(best[0]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--dataset", default="Triz1/so101_v4")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--max-step", type=float, default=12.0)
    args = ap.parse_args()

    policy = ACTPolicy.from_pretrained(args.ckpt).eval().cuda()
    pre, post = make_pre_post_processors(policy_cfg=policy.config, pretrained_path=args.ckpt)
    policy.reset(); pre.reset()
    device = next(policy.parameters()).device

    meta = LeRobotDatasetMetadata(args.dataset)
    robot = SO101Follower(SO101FollowerConfig(
        port="/dev/ttyACM1", id="my_follower",
        cameras={
            "front": OpenCVCameraConfig(index_or_path=f"{REPO_ROOT}/camera-front",
                                        width=640, height=480, fps=FPS, fourcc="MJPG"),
            "wrist": OpenCVCameraConfig(index_or_path=f"{REPO_ROOT}/camera-wrist",
                                        width=640, height=480, fps=FPS, fourcc="MJPG",
                                        rotation=Cv2Rotation.ROTATE_180),
        }))
    robot.connect()

    near = 0
    grasp = 0
    max_areas = []
    for trial in range(1, args.n + 1):
        policy.reset(); pre.reset()
        obs = robot.get_observation()
        q = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
        got_near = False
        got_grasp = False
        best_area = 0.0
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < args.seconds:
            obs = robot.get_observation()
            c = cube_wrist(obs["wrist"])
            if c is not None:
                best_area = max(best_area, c[2])
                if c[2] >= NEAR_AREA:
                    got_near = True

            frame = {
                "observation.state": np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float32),
                "observation.images.front": np.transpose(
                    np.asarray(obs["front"]).astype(np.float32) / 255.0, (2, 0, 1)),
                "observation.images.wrist": np.transpose(
                    np.asarray(obs["wrist"]).astype(np.float32) / 255.0, (2, 0, 1)),
            }
            b = pre(frame)
            out = {}
            for k, v in b.items():
                if torch.is_tensor(v):
                    v = v.to(device).unsqueeze(0) if v.ndim in (1, 3) else v.to(device)
                out[k] = v
            out[OBS_IMAGES] = [out["observation.images.front"], out["observation.images.wrist"]]
            with torch.no_grad():
                a = policy.model(out)[0]
            vals = np.asarray(post(a.cpu())).reshape(-1, 6)[0]
            cur = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
            vals = cur + np.clip(vals - cur, -args.max_step, args.max_step)

            if got_near and vals[5] < CLOSE_GRIP:
                got_grasp = True

            robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, vals)})
            time.sleep(1.0 / FPS)

        near += int(got_near)
        grasp += int(got_grasp)
        max_areas.append(best_area)
        print(f"  第 {trial}/{args.n} 次: 接近={'✅' if got_near else '❌'} "
              f"夹取发起={'✅' if got_grasp else '❌'} 最大面积={best_area:.0f}", flush=True)
        # 让操作者复位方块
        print("    → 请把方块放回桌上，5 秒后继续", flush=True)
        time.sleep(8)

    print(f"\n===== 结果 =====")
    print(f"接近成功率: {near}/{args.n} = {near/args.n*100:.0f}%")
    print(f"夹取发起率: {grasp}/{args.n} = {grasp/args.n*100:.0f}%")
    print(f"最大面积中位: {np.median(max_areas):.0f}（阈值 {NEAR_AREA:.0f}）")
    robot.disconnect()


if __name__ == "__main__":
    main()
