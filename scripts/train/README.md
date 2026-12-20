# 训练

本目录不包含训练脚本。训练由 LeRobot CLI 完成，数据集和模型权重不在此仓库中。

关键配置：

- 策略：ACT，51.6M 参数，chunk size 100
- 训练：batch 4 × 梯度累积 8，lr 1e-5，12,000 步热启动
- 框架：LeRobot 0.7.0

示例命令：

```bash
lerobot-train \
  --dataset.repo_id=<dataset-repo> \
  --policy.type=act \
  --policy.device=cuda \
  --output_dir=outputs/train/act_so101
```

具体参数按所用 LeRobot 版本调整。`outputs/` 已被 `.gitignore` 忽略，训练产物不应提交。
