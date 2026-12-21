# 等量数据对照实验设计

目标：在完整 episode 基数相同、纠错片段数量相同、训练预算相同的条件下，比较随机纠错和定向纠错。

## 分组

| 组 | 完整 episode | 短纠错片段 | 总记录 | 说明 |
|---|---:|---:|---:|---|
| A | 120 | 28 随机 | 148 | 现有 v4 数据 |
| B | 120 | 28 定向 | 148 | 从 33 条定向短片段中固定种子取 28 条 |

A 组 episode 列表：[`ab_a_v4_episodes.txt`](../manifests/ab_a_v4_episodes.txt)  
B 组 episode 列表：[`ab_b_targeted28_episodes.txt`](../manifests/ab_b_targeted28_episodes.txt)  
B 组选中的 28 条：[`ab_b_targeted28_selected.txt`](../manifests/ab_b_targeted28_selected.txt)

B 组选择规则：

- 只使用 `source=targeted_dagger`、`kind=segment` 的 33 条短片段。
- 使用固定随机种子 `42` 抽取 28 条。
- 排除 v5 中 1 条完整定向 episode 和未抽中的 5 条短片段。

## 训练配置

A/B 使用相同配置：

- 数据集：`Triz1/so101_v5`
- 策略：ACT
- 训练步数：12,000（或 checkpoint sweep 选定的统一预算）
- batch 4 × gradient accumulation 8
- seed 1000
- 输出目录不同，其他参数相同

A 组示例：

```bash
lerobot-train \
  --dataset.repo_id=Triz1/so101_v5 \
  --dataset.episodes="[0,1,2,...,147]" \
  --policy.type=act --policy.device=cuda --policy.push_to_hub=false \
  --output_dir=outputs/train/ab_a_v4 \
  --batch_size=4 --steps=12000 --save_freq=4000 --log_freq=200 \
  --accelerator.gradient_accumulation.steps=8 --seed=1000
```

B 组示例：

```bash
lerobot-train \
  --dataset.repo_id=Triz1/so101_v5 \
  --dataset.episodes="[0,1,2,...,119,148,149,150,151,152,154,155,156,157,158,161,162,163,164,166,167,168,169,170,171,172,173,174,177,178,179,180,181]" \
  --policy.type=act --policy.device=cuda --policy.push_to_hub=false \
  --output_dir=outputs/train/ab_b_targeted28 \
  --batch_size=4 --steps=12000 --save_freq=4000 --log_freq=200 \
  --accelerator.gradient_accumulation.steps=8 --seed=1000
```

列表中 `...` 仅用于展示，实际命令需填入 `ab_a_v4_episodes.txt` / `ab_b_targeted28_episodes.txt` 的完整列表。

## 评测

- 同一场景、同一协议，n=20 或 n=30。
- 操作者目视判定，Wilson 95% CI。
- 记录成功、失败阶段、失败模式和耗时。
- 建议同时给出阶段成功率：接近、夹住、抬起、搬运、投放。
- 训练预算、数据预算和场景基线必须一致。

## 结论口径

- 如果 B 组显著优于 A 组，支持“定向短纠错片段优于随机短纠错片段”的判断。
- 如果没有显著差异，不能继续写“定向纠错已被证明更有效”；应改成“未观察到可测差异”。
- 该实验不能证明完整示教本身的效果，实验对象是短纠错片段。
