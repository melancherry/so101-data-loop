# Episode manifests

逐条记录 v3 / v4 / v5 的 episode 类型、来源、起始状态和帧数。

| 文件 | 对应数据集 | 完整 episode | 短纠错片段 | 总记录 | 总帧数 |
|---|---|---:|---:|---:|---:|
| [`so101_v3_episodes.csv`](so101_v3_episodes.csv) | `Triz1/so101_v3` | 120 | 0 | 120 | 76,043 |
| [`so101_v4_episodes.csv`](so101_v4_episodes.csv) | `Triz1/so101_v4` | 120 | 28 | 148 | 81,165 |
| [`so101_v5_episodes.csv`](so101_v5_episodes.csv) | `Triz1/so101_v5` | 121 | 61 | 182 | 88,126 |

A/B 对照用的 episode 列表：

- [`ab_a_v4_episodes.txt`](ab_a_v4_episodes.txt)：120 完整 + 28 随机短片段
- [`ab_b_targeted28_episodes.txt`](ab_b_targeted28_episodes.txt)：120 完整 + 28 定向短片段
- [`ab_b_targeted28_selected.txt`](ab_b_targeted28_selected.txt)：固定种子抽中的 28 条定向片段

字段与统计口径见 [docs/dataset-composition.md](../docs/dataset-composition.md)，实验设计见 [docs/ab-experiment.md](../docs/ab-experiment.md)。
