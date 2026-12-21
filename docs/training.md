# 训练与 checkpoint sweep

## v5 原始训练

- 数据：`Triz1/so101_v5`，182 条记录 / 88,126 帧。
- 策略：ACT，51.6M 参数，chunk size 100。
- 训练：batch 4 × gradient accumulation 8，等效 batch 32；seed 1000。
- 原始配置：12,000 steps；保存 4,000 / 8,000 / 12,000。
- 原始 checkpoint：`outputs/train/v5_2310/checkpoints/012000/pretrained_model`。

## 当前 30k 训练 sweep

2026-12-21 启动一次 30,000-step 训练，保持数据和训练配置不变，只延长训练预算并保存中间 checkpoint。

- 数据集：`Triz1/so101_v5`
- 训练步数：30,000
- 保存间隔：每 4,000 steps
- 日志间隔：每 200 steps
- 日志：`/tmp/v5_sweep_30k.log`
- 输出：`outputs/train/v5_sweep_30k_20261221`
- 训练曲线：完成训练后由 `scripts/train/plot_training.py` 生成。

## Checkpoint sweep 是什么

Checkpoint sweep 不是重新训练多个模型，而是一次较长训练中保存多个 checkpoint，然后按同一评测协议比较这些 checkpoint。

流程：

1. 训练时每 4,000 或 5,000 步保存一个 checkpoint。
2. 对每个 checkpoint 使用相同的数据、场景和评测协议。
3. 记录每个 checkpoint 的指标：
   - 离线 l1_loss / kld_loss；
   - 真机成功率（n=20 或 n=30）；
   - 失败阶段和失败模式；
   - 推理延迟和动作稳定性。
4. 画出“训练步数 vs 指标”曲线，找到性能开始平台化的步数。
5. 选择平台期附近、而不是偶然最高的 checkpoint。

目的：

- 判断当前结果受限于训练不足，还是数据质量/覆盖。
- 判断 12,000 steps 是否已经接近平台。
- 避免只在测试集上挑“最好的一次”造成偏差。

推荐 sweep 点：12k、20k、30k。若资源允许，保留所有 4k 间隔 checkpoint。

## 评测口径

- 真机：n=20 或 n=30，单次 25 s，固定场景，操作者目视判定，Wilson 95% CI。
- 离线：固定验证 episode 或固定 batch 的 l1_loss / kld_loss。
- 先用离线曲线筛掉明显退化的 checkpoint，再做真机 n=20/30。
- 最终报告同时给出训练预算、数据构成和样本量。

## 注意

- checkpoint sweep 必须保持完整 episode / 短纠错片段的构成不变。
- 不能因为某个 checkpoint 在某次测试中偶然更高就采纳它。
- 训练曲线只说明拟合，不替代真机成功率。
