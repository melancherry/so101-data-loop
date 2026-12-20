---
license: apache-2.0
tags:
  - so101
  - lerobot
  - calibration
---

# SO-101 主从臂标定文件

LeRobot 格式的 SO-101 标定参数，用于复现实验或在新机器上快速对齐。

## 文件

| 文件 | 原路径 | 说明 |
|---|---|---|
| `follower_my_follower.json` | `~/.cache/huggingface/lerobot/calibration/robots/so_follower/my_follower.json` | 从臂（执行） |
| `leader_my_leader.json` | `~/.cache/huggingface/lerobot/calibration/teleoperators/so_leader/my_leader.json` | 主臂（遥操作） |

## 恢复方法

把文件放回对应路径（文件名必须与机器人 id 一致）：

```bash
mkdir -p ~/.cache/huggingface/lerobot/calibration/robots/so_follower
mkdir -p ~/.cache/huggingface/lerobot/calibration/teleoperators/so_leader
cp follower_my_follower.json ~/.cache/huggingface/lerobot/calibration/robots/so_follower/my_follower.json
cp leader_my_leader.json     ~/.cache/huggingface/lerobot/calibration/teleoperators/so_leader/my_leader.json
```

然后在代码中使用相同的 id：`SO101FollowerConfig(port=..., id="my_follower")`。

## 字段说明

每个关节包含 4 项：

| 字段 | 含义 |
|---|---|
| `id` | 舵机 ID（1–6 对应 pan/lift/elbow/wflex/wroll/gripper） |
| `drive_mode` | 0 = 正向，1 = 反向 |
| `homing_offset` | 零点偏移（把当前位置写为 0 的补偿值） |
| `range_min` / `range_max` | 软件限位（编码器原始值） |

## 注意

- **标定与具体机器绑定**：舵机装配角度变了（拆装、换齿轮）标定就失效
- 本机曾调整过 `wrist_roll` 的 `homing_offset`（−1161 → −11），使夹爪与主臂对齐
- 跨机器直接复用可能让姿态偏差，**建议只作为参考，实际使用前重新标定**
- `range_min/max` 是编码器原始计数，不是角度
