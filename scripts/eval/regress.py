#!/usr/bin/env python3
"""具身策略回归评测工具。

用法：
    # 1) 跑一轮评测，写入台账
    python regress.py run --ckpt <路径> --label v5 --n 20 --seconds 25

    # 2) 对比两轮，输出回归报告（Markdown）
    python regress.py compare --base v4 --cand v5

    # 3) 查看台账
    python regress.py list

设计要点
--------
* 成功判定采用操作者口径：**评测结束时桌上找不到方块 = 已入盒**。
* 每轮记录 front 画面的 dHash 作为"场景基线指纹"；两轮指纹差异过大时，
  报告会明确警告"场景变更，对比结论不可信"——这是本工具存在的首要原因。
* 台账为 JSONL，可直接入库（SQLite/数仓），也可作为 CI 产物。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import time
from pathlib import Path

import cv2
import numpy as np
import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
LEDGER = REPO_ROOT / "runs" / "ledger.jsonl"
WS = str(REPO_ROOT)
FPS = 30
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
PARK = np.array([18.4, -103.6, 96.3, 78.7, -96.8, 8.2], dtype=np.float64)
TABLE_ROI = (150, 30, 630, 210)          # 桌面区域（排除盒子）
DHASH_THRESHOLD = 12                      # 汉明距离超过即判定场景变更


# ---------------------------------------------------------------- 工具函数
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    s = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - s) / d), min(1.0, (c + s) / d))


def dhash(img_bgr, size: int = 8) -> str:
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (size + 1, size))
    diff = g[:, 1:] > g[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def detect_cube(frame_bgr, vmin: int = 175):
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (20, 105, vmin), (35, 255, 255))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, st, ct = cv2.connectedComponentsWithStats(m)
    best = None
    for i in range(1, n):
        a = int(st[i, cv2.CC_STAT_AREA])
        if a < 150:
            continue
        if best is None or a > best[0]:
            best = (a, ct[i])
    if best is None:
        return None
    return {"x": float(best[1][0]), "y": float(best[1][1]), "area": best[0]}


def cube_on_table(frame_bgr):
    c = detect_cube(frame_bgr)
    if c is None:
        return None
    x1, y1, x2, y2 = TABLE_ROI
    if x1 <= c["x"] <= x2 and y1 <= c["y"] <= y2:
        return c
    return None


# ---------------------------------------------------------------- run
def cmd_run(args) -> None:
    from lerobot.cameras.configs import Cv2Rotation
    from lerobot.cameras.opencv import OpenCVCameraConfig
    from lerobot.policies import make_pre_post_processors
    from lerobot.policies.act.modeling_act import ACTPolicy
    from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
    from lerobot.utils.constants import OBS_IMAGES

    policy = ACTPolicy.from_pretrained(args.ckpt).eval().cuda()
    pre, post = make_pre_post_processors(policy_cfg=policy.config, pretrained_path=args.ckpt)
    policy.reset(); pre.reset()
    device = next(policy.parameters()).device

    robot = SO101Follower(SO101FollowerConfig(
        port="/dev/ttyACM1", id="my_follower",
        cameras={
            "front": OpenCVCameraConfig(index_or_path=f"{WS}/camera-front",
                                        width=640, height=480, fps=FPS, fourcc="MJPG"),
            "wrist": OpenCVCameraConfig(index_or_path=f"{WS}/camera-wrist",
                                        width=640, height=480, fps=FPS, fourcc="MJPG",
                                        rotation=Cv2Rotation.ROTATE_180),
        }))
    robot.connect()

    # 场景基线指纹
    base_img = cv2.cvtColor(robot.get_observation()["front"], cv2.COLOR_RGB2BGR)
    scene_hash = dhash(base_img)
    cv2.imwrite(f"/tmp/scene_{args.label}.png", base_img)
    print(f"场景指纹 {scene_hash}", flush=True)

    def move_to(target, steps=18):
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
            if cube_on_table(cv2.cvtColor(o["front"], cv2.COLOR_RGB2BGR)) is not None:
                return True
            time.sleep(0.4)
        return False

    trials = []
    for i in range(1, args.n + 1):
        print(f"\n===== {args.label} 第 {i}/{args.n} 次 =====", flush=True)
        if not wait_ready():
            print("   ⚠️ 等不到桌上的方块，跳过", flush=True)
            continue
        move_to(PARK)
        policy.reset(); pre.reset()

        writer = cv2.VideoWriter(f"/tmp/{args.label}_{i}.mp4",
                                 cv2.VideoWriter_fourcc(*"mp4v"), FPS, (640, 480))
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < args.seconds:
            obs = robot.get_observation()
            writer.write(cv2.cvtColor(obs["front"], cv2.COLOR_RGB2BGR))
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
            time.sleep(1.0 / FPS)
        writer.release()
        dur = time.perf_counter() - t0

        move_to(PARK, 15)
        time.sleep(0.4)
        o = robot.get_observation()
        img = cv2.cvtColor(o["front"], cv2.COLOR_RGB2BGR)
        on_table = cube_on_table(img)
        wrist_cube = detect_cube(cv2.cvtColor(o["wrist"], cv2.COLOR_RGB2BGR))
        success = int(on_table is None)          # 操作者口径：桌上没有 = 已入盒
        mode = "success" if success else ("in_gripper" if wrist_cube and wrist_cube["area"] > 3000 else "left_on_table")
        cv2.imwrite(f"/tmp/{args.label}_{i}_end.png", img)
        trials.append({"trial": i, "success": success, "mode": mode,
                       "duration_s": round(dur, 1)})
        print(f"  {'✅ 成功' if success else '❌ 失败'}  用时 {dur:.1f}s  模式 {mode}", flush=True)
        if i < args.n:
            print("  → 请把方块放回桌上（检测到后自动继续）", flush=True)

    robot.disconnect()

    k = sum(t["success"] for t in trials)
    lo, hi = wilson(k, len(trials))
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "label": args.label, "ckpt": args.ckpt, "n": len(trials), "success": k,
        "rate": k / max(len(trials), 1), "ci_low": lo, "ci_high": hi,
        "seconds": args.seconds, "max_step": args.max_step,
        "scene_hash": scene_hash, "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "trials": trials,
    }
    with LEDGER.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"\n===== {args.label}: {k}/{len(trials)} = {k/max(len(trials),1)*100:.0f}% "
          f"(95% CI {lo*100:.0f}–{hi*100:.0f}%) =====", flush=True)
    print(f"已写入台账 {LEDGER}", flush=True)


# ---------------------------------------------------------------- compare
def load_ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]


def latest(entries, label):
    hits = [e for e in entries if e["label"] == label]
    return hits[-1] if hits else None


def cmd_compare(args) -> None:
    entries = load_ledger()
    base = latest(entries, args.base)
    cand = latest(entries, args.cand)
    if not base or not cand:
        print("台账里找不到指定的 label:", args.base, args.cand)
        return

    dist = hamming(base["scene_hash"], cand["scene_hash"])
    same_scene = dist <= DHASH_THRESHOLD
    d_rate = (cand["rate"] - base["rate"]) * 100
    verdict = "改善" if d_rate > 5 else ("退化" if d_rate < -5 else "无显著变化")

    def mode_stat(e, key):
        return sum(1 for t in e["trials"] if t["mode"] == key)

    def mode_rate(e, key):
        n = max(len(e["trials"]), 1)
        return mode_stat(e, key) / n

    def mode_cell(e, key):
        count = mode_stat(e, key)
        return f"{count}/{len(e['trials'])}（{count / max(len(e['trials']), 1) * 100:.0f}%）"

    lines = []
    lines.append(f"# 回归报告：{args.base} → {args.cand}\n")
    lines.append(f"生成时间：{dt.datetime.now():%Y-%m-%d %H:%M}\n")
    lines.append("## 1. 变更说明\n")
    lines.append(f"- 基线版本：`{args.base}`｜权重 `{base['ckpt']}`")
    lines.append(f"- 候选版本：`{args.cand}`｜权重 `{cand['ckpt']}`")
    lines.append(f"- 评测配置：每次 {cand['seconds']:.0f} s，单步限幅 {cand['max_step']:.0f}°，"
                 f"样本量 n={cand['n']}")
    if base.get("source") or cand.get("source"):
        lines.append(f"- 判定来源：基线「{base.get('source','—')}」；候选「{cand.get('source','—')}」")
    lines.append("")
    lines.append("## 2. 场景基线校验\n")
    lines.append(f"- 基线指纹：`{base['scene_hash']}`")
    lines.append(f"- 候选指纹：`{cand['scene_hash']}`")
    lines.append(f"- 汉明距离：**{dist}**（阈值 {DHASH_THRESHOLD}）")
    lines.append(f"- 结论：{'✅ 场景一致，对比有效' if same_scene else '❌ **场景已变更，以下对比结论不可信**'}\n")

    lines.append("## 3. 主指标对比\n")
    lines.append("| 指标 | 基线 | 候选 | 变化 | 判定 |")
    lines.append("|---|---|---|---|---|")
    lines.append(f"| 任务成功率 | {base['rate']*100:.0f}%（{base['success']}/{base['n']}） "
                 f"| {cand['rate']*100:.0f}%（{cand['success']}/{cand['n']}） "
                 f"| {d_rate:+.0f} pp | {'✅ ' if d_rate > 5 else ('❌ ' if d_rate < -5 else '— ')}{verdict} |")
    lines.append(f"| 95% 置信区间 | {base['ci_low']*100:.0f}–{base['ci_high']*100:.0f}% "
                 f"| {cand['ci_low']*100:.0f}–{cand['ci_high']*100:.0f}% | — | — |")
    avg_b = np.mean([t["duration_s"] for t in base["trials"]])
    avg_c = np.mean([t["duration_s"] for t in cand["trials"]])
    lines.append(f"| 平均单次耗时 | {avg_b:.1f} s | {avg_c:.1f} s | {avg_c-avg_b:+.1f} s | — |")
    lines.append("")

    lines.append("## 4. 失败模式分布\n")
    lines.append("| 模式 | 基线 | 候选 |")
    lines.append("|---|---|---|")
    for key, name in (("success", "成功"), ("left_on_table", "方块留在桌面"),
                      ("in_gripper", "结束时仍在夹爪")):
        lines.append(f"| {name} | {mode_cell(base, key)} | {mode_cell(cand, key)} |")
    lines.append("")

    lines.append("## 5. 结论\n")
    if not same_scene:
        lines.append("**本次对比无效**：两轮评测的场景基线不一致（相机/物体位置变动）。"
                     "请先在固化场景下重跑基线，再与候选版本对比。\n")
    else:
        lines.append(f"- 主指标{'改善' if d_rate > 5 else ('退化' if d_rate < -5 else '基本持平')}"
                     f"：{base['rate']*100:.0f}% → {cand['rate']*100:.0f}%（{d_rate:+.0f} pp）。")
        if d_rate > 5 and mode_rate(cand, "in_gripper") > mode_rate(base, "in_gripper"):
            lines.append("- ⚠️ 候选版本“结束时仍在夹爪”的占比上升，提示搬运/投放阶段可能变慢或卡住。")
        if abs(avg_c - avg_b) > 3:
            lines.append(f"- ⚠️ 平均耗时变化 {avg_c-avg_b:+.1f} s，需确认是否影响验收时限。")
        lines.append(f"- 建议：{'采纳候选版本' if d_rate > 5 else '维持基线版本'}。\n")

    md = "\n".join(lines)
    out = Path(WS) / f"回归报告_{args.base}_to_{args.cand}.md"
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"\n已保存：{out}")


def cmd_list(args) -> None:
    for e in load_ledger():
        print(f"{e['timestamp']}  {e['label']:<8} n={e['n']:<3} "
              f"成功率={e['rate']*100:5.1f}%  CI={e['ci_low']*100:.0f}-{e['ci_high']*100:.0f}%  "
              f"scene={e['scene_hash']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ckpt", required=True)
    r.add_argument("--label", required=True)
    r.add_argument("--n", type=int, default=20)
    r.add_argument("--seconds", type=float, default=25)
    r.add_argument("--max-step", type=float, default=12.0)
    r.set_defaults(func=cmd_run)
    c = sub.add_parser("compare")
    c.add_argument("--base", required=True)
    c.add_argument("--cand", required=True)
    c.set_defaults(func=cmd_compare)
    l = sub.add_parser("list")
    l.set_defaults(func=cmd_list)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
