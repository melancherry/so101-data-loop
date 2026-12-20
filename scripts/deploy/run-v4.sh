#!/usr/bin/env bash
# 运行 v4 策略（含 28 条纠错训练）
# 用法：先激活你的 LeRobot 环境，再执行 ./run-v4.sh [秒数] [最大单步]
set -u
SECS="${1:-35}"
STEP="${2:-12}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

CKPT="${CKPT:-outputs/train/v4_2109/checkpoints/012000/pretrained_model}"
DATASET="${DATASET:-Triz1/so101_v4}"

python -u scripts/deploy/safe_deploy.py \
  --ckpt "$CKPT" \
  --dataset "$DATASET" \
  --seconds "$SECS" --home --max-step "$STEP" \
  --video "/tmp/v4_$(date +%H%M%S).mp4" \
  --check-cube --cube-max-offset 999
