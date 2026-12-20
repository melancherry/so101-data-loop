#!/usr/bin/env python3
"""v5 评测（在线判定版）：动作过程中实时判断方块是否进盒。

判定：方块质心落在盒子多边形内，且持续 10 帧（≈0.33s），才算成功。
优点：不受操作者复位干扰；同时记录"首次进盒时间"。

另外记录每次的录像，便于人工复核。
"""
from __future__ import annotations

import argparse
import csv
import os
import time

import cv2
import numpy as np
import torch

from lerobot.cameras.configs import Cv2Rotation
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.policies import make_pre_post_processors
from lerobot.policies.act.modeling_act import ACTPolicy
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
from lerobot.utils.constants import OBS_IMAGES

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FPS = 30
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
BOX_POLY = np.array([[80, 215], [320, 235], [310, 470], [25, 440]], np.int32)
PARK = np.array([18.4, -103.6, 96.3, 78.7, -96.8, 8.2], dtype=np.float64)
TABLE_ROI = (150, 30, 620, 200)


def find_yellow(frame_rgb, vmin, box_only=False):
    """box_only=True 时只在盒子多边形内搜索（盒内阴影用低阈值也不怕桌面误检）。"""
    hsv = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2HSV)
    m = cv2.inRange(hsv, (20, 105, vmin), (35, 255, 255))
    if box_only:
        roi = np.zeros_like(m)
        cv2.fillPoly(roi, [BOX_POLY], 255)
        m = cv2.bitwise_and(m, roi)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, st, ct = cv2.connectedComponentsWithStats(m)
    best = None
    for i in range(1, n):
        a = int(st[i, cv2.CC_STAT_AREA])
        if a < 120:
            continue
        if best is None or a > best[0]:
            best = (a, ct[i])
    if best is None:
        return None
    x, y = float(best[1][0]), float(best[1][1])
    return {"x": x, "y": y, "area": best[0],
            "in_box": cv2.pointPolygonTest(BOX_POLY, (x, y), False) >= 0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--dataset", default="Triz1/so101_v5")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--max-step", type=float, default=12.0)
    ap.add_argument("--tag", default="live")
    args = ap.parse_args()

    policy = ACTPolicy.from_pretrained(args.ckpt).eval().cuda()
    pre, post = make_pre_post_processors(policy_cfg=policy.config, pretrained_path=args.ckpt)
    policy.reset(); pre.reset()
    device = next(policy.parameters()).device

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

    def move_to(target, steps=20):
        obs = robot.get_observation()
        q = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
        for _ in range(steps):
            q = q + (target - q) * 0.2
            robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, q)})
            time.sleep(1.0 / FPS)

    def wait_ready(timeout=120.0):
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < timeout:
            o = robot.get_observation()
            c = find_yellow(o["front"], vmin=175)
            if c is not None and not c["in_box"]:
                return True
            time.sleep(0.4)
        return False

    rows = []
    for i in range(1, args.n + 1):
        print(f"\n===== {args.tag} 第 {i}/{args.n} 次 =====", flush=True)
        if not wait_ready():
            print("   ⚠️ 等不到桌上的方块，跳过", flush=True)
            continue
        move_to(PARK, 18)
        policy.reset(); pre.reset()

        writer = cv2.VideoWriter(f"/tmp/{args.tag}_{i}.mp4",
                                 cv2.VideoWriter_fourcc(*"mp4v"), FPS, (640, 480))
        in_box_streak = 0
        first_in_box_t = None
        t0 = time.perf_counter()
        frames = 0
        while time.perf_counter() - t0 < args.seconds:
            obs = robot.get_observation()
            c = find_yellow(obs["front"], vmin=90, box_only=True)   # 只在盒内找，阴影也认
            writer.write(cv2.cvtColor(obs["front"], cv2.COLOR_RGB2BGR))
            if c is not None and c["in_box"]:
                in_box_streak += 1
                if first_in_box_t is None:
                    first_in_box_t = time.perf_counter() - t0
            else:
                in_box_streak = 0
            # 自动判定仅作参考，不提前结束（视频复核为准）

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
                a = policy.select_action(out)
            vals = np.asarray(post(a.cpu())).reshape(-1)[:6]
            cur = np.array([obs[f"{n}.pos"] for n in JOINTS], dtype=np.float64)
            vals = cur + np.clip(vals - cur, -args.max_step, args.max_step)
            robot.send_action({f"{n}.pos": float(v) for n, v in zip(JOINTS, vals)})
            frames += 1
            time.sleep(1.0 / FPS)
        writer.release()

        ok = in_box_streak >= 10   # 仅供参考
        dur = time.perf_counter() - t0
        rows.append({"trial": i, "success": int(ok),
                     "first_in_box_s": None if first_in_box_t is None else round(first_in_box_t, 1),
                     "duration_s": round(dur, 1)})
        print(f"  结果: {'✅ 成功' if ok else '❌ 未进盒'}  "
              f"首次进盒={first_in_box_t if first_in_box_t is None else round(first_in_box_t,1)}s  "
              f"用时={dur:.1f}s", flush=True)
        if i < args.n:
            print("  → 请把方块放回桌上（检测到后自动继续）", flush=True)

    succ = sum(r["success"] for r in rows)
    print(f"\n===== {args.tag}: {succ}/{len(rows)} = {succ/max(len(rows),1)*100:.0f}% =====")
    with open(f"/tmp/{args.tag}_result.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"明细: /tmp/{args.tag}_result.csv", flush=True)
    robot.disconnect()


if __name__ == "__main__":
    main()
