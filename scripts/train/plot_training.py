#!/usr/bin/env python3
"""Parse a LeRobot training log and plot loss curves."""
from __future__ import annotations

import argparse
import csv
import re

import matplotlib.pyplot as plt


PATTERN = re.compile(
    r"\bstep:(\d+)\b.*?\bloss:([-+0-9.eE]+)\b.*?\bl1_loss:([-+0-9.eE]+)\b.*?\bkld_loss:([-+0-9.eE]+)"
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--out-png", required=True)
    ap.add_argument("--out-csv", required=True)
    args = ap.parse_args()

    rows = []
    with open(args.log, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            m = PATTERN.search(line)
            if not m:
                continue
            rows.append(
                {
                    "step": int(m.group(1)),
                    "loss": float(m.group(2)),
                    "l1_loss": float(m.group(3)),
                    "kld_loss": float(m.group(4)),
                }
            )

    if not rows:
        raise SystemExit("no training metric lines found")

    with open(args.out_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["step", "loss", "l1_loss", "kld_loss"])
        writer.writeheader()
        writer.writerows(rows)

    steps = [r["step"] for r in rows]
    l1 = [r["l1_loss"] for r in rows]
    kld = [r["kld_loss"] for r in rows]

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    ax[0].plot(steps, l1, label="l1_loss", color="#1f77b4")
    ax[0].set_title("ACT action loss (l1_loss)")
    ax[0].set_xlabel("step")
    ax[0].set_ylabel("loss")
    ax[0].grid(alpha=0.3)
    ax[0].legend()

    ax[1].plot(steps, kld, label="kld_loss", color="#ff7f0e")
    ax[1].set_title("ACT KL divergence term (kld_loss)")
    ax[1].set_xlabel("step")
    ax[1].set_ylabel("loss")
    ax[1].grid(alpha=0.3)
    ax[1].legend()

    fig.suptitle("SO-101 v5 30k training sweep", y=0.98)
    fig.tight_layout()
    fig.savefig(args.out_png, dpi=160)
    print(f"wrote {args.out_csv} and {args.out_png} ({len(rows)} points)")


if __name__ == "__main__":
    main()
