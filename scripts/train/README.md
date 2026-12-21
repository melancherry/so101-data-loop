# 训练

本目录不包含训练启动脚本。训练由 LeRobot CLI 完成，`plot_training.py` 负责解析训练日志并画 loss 曲线。

关键配置：

- 策略：ACT，51.6M 参数，chunk size 100
- 训练：batch 4 × 梯度累积 8，lr 1e-5，seed 1000
- 原始 v5：12,000 步
- 30k sweep：30,000 步，每 4,000 步保存 checkpoint
- 框架：LeRobot 0.7.0

示例命令：

```bash
lerobot-train \
  --dataset.repo_id=Triz1/so101_v5 \
  --policy.type=act \
  --policy.device=cuda \
  --policy.push_to_hub=false \
  --output_dir=outputs/train/act_so101_v5_30k \
  --batch_size=4 \
  --steps=30000 \
  --save_freq=4000 \
  --log_freq=200 \
  --accelerator.gradient_accumulation.steps=8 \
  --seed=1000
```

训练日志每 200 步输出 `step`、`loss`、`l1_loss`、`kld_loss`。绘图：

```bash
python scripts/train/plot_training.py \
  --log outputs/train/act_so101_v5_30k/train.log \
  --out-png docs/training_curve.png \
  --out-csv docs/training_metrics.csv
```

具体参数按所用 LeRobot 版本调整。`outputs/` 已被 `.gitignore` 忽略，训练产物不应提交。
