# 数据集构成与统计规范

本文档定义 SO-101 三轮数据集的 episode 类型、帧数、来源和对比口径。统计以 LeRobotDataset 的 episode metadata 为准。

## 统计口径

- 完整 episode：从 home pose 开始、包含完整抓取到投放流程的 episode。
- 短纠错片段：DAgger 过程中从策略失败状态人工接管后录制的 segment，不包含完整起始流程。
- 当前用 300 帧作为区分阈值。完整 episode 平均约 631 帧（21 秒），短纠错片段平均约 193 帧（6.4 秒）。

## 三轮数据构成

| 版本 | 完整 episode | 短纠错片段 | 记录总数 | 完整帧数 | 片段帧数 | 总帧数 |
|---|---:|---:|---:|---:|---:|---:|
| v3 | 120 | 0 | 120 | 76,043 | 0 | 76,043 |
| v4 | 120 | 28 | 148 | 76,043 | 5,122 | 81,165 |
| v5 | 121 | 61 | 182 | 76,362 | 11,764 | 88,126 |

v5 的增量：

- 完整 episode：120 → 121（增加 1 条完整定向纠错）
- 短纠错片段：0 → 61（28 条随机 + 33 条定向）
- 记录总数：120 → 182

v5 的来源拆分：

| 来源 | 完整 episode | 短纠错片段 | 记录数 |
|---|---:|---:|---:|
| v3 基础完整示教 | 120 | 0 | 120 |
| v4 随机 DAgger | 0 | 28 | 28 |
| v5 定向 DAgger | 1 | 33 | 34 |
| 合计 | 121 | 61 | 182 |

## 使用方式

- 对外报告必须同时写明：`121 条完整 episode + 61 条短纠错片段，共 182 条记录 / 88,126 帧`。
- 不能把 182 条记录写成 182 条完整示教。
- 比较 v3 / v4 / v5 或做 A/B 时，先区分完整 episode 和短片段，避免数据量和数据类型的混淆。
- 推荐对照：v4（120 完整 + 28 随机短片段）对 B 组（120 完整 + 28 定向短片段）。B 组从 33 条定向短片段中固定种子取 28 条。

## 逐条清单

- [`manifests/so101_v3_episodes.csv`](../manifests/so101_v3_episodes.csv)
- [`manifests/so101_v4_episodes.csv`](../manifests/so101_v4_episodes.csv)
- [`manifests/so101_v5_episodes.csv`](../manifests/so101_v5_episodes.csv)

清单字段：

| 字段 | 含义 |
|---|---|
| `episode_index` | LeRobotDataset episode 编号 |
| `source` | `base_full` / `random_dagger` / `targeted_dagger` |
| `kind` | `full` / `segment` |
| `start_state` | `home` / `mid_task` / `unknown` |
| `frames` | episode 帧数 |
| `seconds` | 帧数 / 30 fps |

## 当前数据卡

Hugging Face 数据集：`Triz1/so101_v5`，公开访问。数据卡应与本文件保持一致。
