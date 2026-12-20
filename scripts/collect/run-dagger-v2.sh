#!/usr/bin/env bash
# DAgger 第二轮：策略用 v4（含第一轮纠错），数据格式沿用 so101_v4
# c=对齐主臂  s=开始遥操作录制  c=结束并保存  h=手动归位  q=退出
# 先激活你的 LeRobot 环境，再执行 ./run-dagger-v2.sh
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

CKPT="${CKPT:-outputs/train/v4_2109/checkpoints/012000/pretrained_model}"
REF_DATASET="${REF_DATASET:-Triz1/so101_v4}"
OUT_DATASET="${OUT_DATASET:-Triz1/dagger_r2}"

python scripts/collect/dagger_v2.py --keys \
  --ckpt "$CKPT" \
  --ref-dataset "$REF_DATASET" \
  --out "$OUT_DATASET"
