#!/usr/bin/env python3
"""Placement guide: show the live camera with the training cube position marked.

The policy was trained with the cube at a fixed spot; a few centimetres of
placement error is enough to break the rollout. Put the cube inside the green
circle. Keys: q / Esc to quit.
"""
import os
import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageTk

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEVICE = os.environ.get("CAM_DEVICE", os.path.join(REPO_ROOT, "camera-front"))
TARGET = (349, 109)      # 训练参考帧里方块中心的像素坐标
RADIUS = 26

cap = cv2.VideoCapture(DEVICE, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

root = tk.Tk()
root.title("place the cube in the circle")
label = tk.Label(root, bg="black")
label.pack()
status = tk.Label(root, text="", bg="black", fg="white", font=("sans", 12))
status.pack(fill="x")

keep = {}


def cube_offset(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (20, 120, 110), (38, 255, 255))
    roi = np.zeros_like(mask)
    roi[40:240, 180:480] = 255            # 只找桌面中区，避开瓶子和盒子
    mask = cv2.bitwise_and(mask, roi)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, _, st, ct = cv2.connectedComponentsWithStats(mask)
    best = None
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < 200:
            continue
        if best is None or st[i, cv2.CC_STAT_AREA] > best[0]:
            best = (st[i, cv2.CC_STAT_AREA], ct[i])
    if not best:
        return None
    cx, cy = best[1]
    return float(cx - TARGET[0]), float(cy - TARGET[1])


def tick() -> None:
    ok, frame = cap.read()
    if ok and frame is not None:
        cv2.circle(frame, TARGET, RADIUS, (0, 255, 0), 2)
        off = cube_offset(frame)
        if off:
            dx, dy = off
            dist = (dx * dx + dy * dy) ** 0.5
            ok_now = dist <= RADIUS
            cv2.putText(frame, f"dx={dx:+.0f} dy={dy:+.0f}", (10, 470),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0) if ok_now else (0, 0, 255), 2)
            status.configure(text=("✓ 位置正确" if ok_now else f"偏差 {dist:.0f} 像素，请移动方块"),
                             fg="green" if ok_now else "red")
        else:
            status.configure(text="未检测到方块", fg="yellow")
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        photo = ImageTk.PhotoImage(Image.fromarray(rgb).resize((640, 480), Image.BILINEAR))
        keep["img"] = photo
        label.configure(image=photo)
    root.after(50, tick)


root.bind("<Escape>", lambda _e: root.destroy())
root.bind("q", lambda _e: root.destroy())
tick()
root.mainloop()
cap.release()
