#!/usr/bin/env python3
"""棋盘格相机标定：自动采集 + cv2.calibrateCamera。

用法：
    python auto_calib.py --cam front --seconds 90

操作：拿着棋盘纸在相机前缓慢移动（改变距离、倾角、位置），脚本自动抓取
      "彼此差异足够大"的帧，结束后直接输出内参。
"""
from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATTERN = (9, 6)          # 内角点 列×行
SQUARE_MM = 15.0          # 格边长 mm
ISAAC_APERTURE_MM = 20.955  # 仿真相机的 horizontalAperture


def open_cam(name: str):
    dev = f"{REPO_ROOT}/camera-{name}"
    cap = cv2.VideoCapture(dev, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    return cap


def find_corners(gray):
    flags = cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE
    ok, corners = cv2.findChessboardCorners(gray, PATTERN, flags)
    if not ok:
        return None
    return cv2.cornerSubPix(
        gray, corners, (11, 11), (-1, -1),
        (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001))


def similar(a, b, thresh=12.0):
    """两帧角点布局是否太像（像素平均距离）。"""
    return np.linalg.norm(a.reshape(-1, 2) - b.reshape(-1, 2), axis=1).mean() < thresh


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", default="front")
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--out", default="/tmp/calib")
    args = ap.parse_args()

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.png"):
        f.unlink()

    cap = open_cam(args.cam)
    for _ in range(15):
        cap.read()

    objp = np.zeros((PATTERN[0] * PATTERN[1], 3), np.float32)
    objp[:, :2] = np.mgrid[0:PATTERN[0], 0:PATTERN[1]].T.reshape(-1, 2) * SQUARE_MM

    kept, objpoints, imgpoints = [], [], []
    t0 = time.time()
    print(f"开始采集（{args.seconds:.0f} 秒）：请拿着棋盘纸在相机前移动", flush=True)
    while time.time() - t0 < args.seconds:
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        c = find_corners(gray)
        if c is None:
            continue
        if any(similar(c, k) for k in kept):
            continue
        kept.append(c)
        objpoints.append(objp.copy())
        imgpoints.append(c.copy())
        idx = len(kept)
        cv2.imwrite(str(out / f"{args.cam}_{idx:02d}.png"), frame)
        span = float(np.linalg.norm(c.reshape(-1, 2).max(0) - c.reshape(-1, 2).min(0)))
        print(f"  [{idx:2d}] 已采集  角点跨度 {span:.0f}px", flush=True)
    cap.release()

    n = len(imgpoints)
    print(f"\n共采集 {n} 帧", flush=True)
    if n < 8:
        print("帧数不足（需要 ≥8），请重试并让棋盘出现在更多姿态", flush=True)
        return

    h, w = 480, 640
    rms, K, dist, rvecs, tvecs = cv2.calibrateCamera(objpoints, imgpoints, (w, h), None, None)
    fx, fy = K[0, 0], K[1, 1]
    cx, cy = K[0, 2], K[1, 2]
    fov_h = 2 * np.degrees(np.arctan(w / (2 * fx)))
    fov_v = 2 * np.degrees(np.arctan(h / (2 * fy)))
    focal_mm = fx * ISAAC_APERTURE_MM / w

    print(f"\n===== 标定结果（{n} 帧）=====")
    print(f"RMS 重投影误差: {rms:.3f} px   {'✅ 好' if rms < 0.5 else '⚠️ 偏差偏大'}")
    print(f"fx = {fx:.2f}  fy = {fy:.2f}")
    print(f"cx = {cx:.2f}  cy = {cy:.2f}")
    print(f"水平 FOV = {fov_h:.1f}°   垂直 FOV = {fov_v:.1f}°")
    print(f"畸变 k1={dist[0,0]:.4f} k2={dist[0,1]:.4f} p1={dist[0,2]:.5f} p2={dist[0,3]:.5f}")
    print(f"\n填入 Isaac Sim 的数值（horizontalAperture={ISAAC_APERTURE_MM}）:")
    print(f"    float focalLength = {focal_mm:.4f}")
    print(f"    # 真机竖直 FOV 对应 verticalAperture = {ISAAC_APERTURE_MM * fov_v / fov_h:.4f}")

    np.savez(str(out / f"calib_{args.cam}.npz"), K=K, dist=dist, rms=rms,
             objpoints=np.array(objpoints, dtype=object),
             imgpoints=np.array(imgpoints, dtype=object))
    print(f"\n已保存: {out}/calib_{args.cam}.npz", flush=True)


if __name__ == "__main__":
    main()
