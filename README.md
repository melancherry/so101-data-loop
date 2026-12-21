# SO-101 失败驱动数据闭环

[English](README.en.md) | 中文

SO-101 模仿学习项目的真机代码，包含遥操作数据、ACT / SmolVLA 部署、DAgger 采集、版本回归和实验文档。

作品集页面的配套代码仓库，包含代码、报告和成功 rollout 视频；原始数据集和模型权重托管在 Hugging Face，不在此仓库。

- 数据集：[Triz1/so101_v5](https://huggingface.co/datasets/Triz1/so101_v5)
- 模型：[Triz1/act_so101_v5](https://huggingface.co/Triz1/act_so101_v5)

## 项目目标

在低成本 SO-101 机械臂上完成真实的模仿学习闭环：

```text
teleoperation -> dataset -> training -> checkpoint -> inference -> rollout -> evaluation
```

任务是抓取黄色方块并放入纸盒。项目重点是让策略改进可测量、可复现：固定场景基线、记录失败模式、用定向示教补数据、对策略版本做回归。

## 结果

| 轮次 | 数据构成 | 任务成功率 | 95% Wilson 置信区间 |
|---|---|---:|---:|
| v3 | 120 完整 episode | 0%（0/10） | 0–28% |
| v4 | 120 完整 + 28 短纠错片段 | 0%（0/10） | 0–28% |
| v5 | 121 完整 + 61 短纠错片段 | 60%（12/20） | 39–78% |

- 数据集：182 条记录 = 121 条完整 episode + 61 条短纠错片段；88,126 帧（完整 76,362 + 片段 11,764），30 fps，双相机视角。
- 数据构成和逐条清单：[docs/dataset-composition.md](docs/dataset-composition.md)、[manifests/](manifests/README.md)。
- 失败模式：夹空约 25%，搬运中掉落约 25%，投放偏移约 30%，超时未完成约 20%。
- 场景敏感度：固定基线 60%；相机前移约 30% 后 0%（n=20）。
- 报告记录了 8 类缺陷（D1–D8）。
- 模型对比：ACT 51.6M / 28 ms；SmolVLA 微调版 450M / 209 ms。
- 报告中的 60% 由操作者目视判定；该场景下自动成功判定不可靠（D8）。

## 项目材料

| 文档 | 用途 |
|---|---|
| [项目报告](docs/project-report.md) | 完整项目叙事：动机、系统、数据、模型、评测、结果和下一步 |
| [数据采集协议](docs/data-collection-protocol.md) | 任务定义、硬件配置、数据格式、episode 语义、DAgger 流程和质检 |
| [采集与实验日志](docs/collect-log.md) | 按时间记录数据版本、评测、回归和决策 |
| [实验记录](docs/experiment-log.md) | v3 / v4 / v5 数据迭代、失败模式、场景漂移和视频证据清单 |
| [训练与 checkpoint sweep](docs/training.md) | 训练预算、checkpoint 保存与评测方法 |
| [等量数据对照实验](docs/ab-experiment.md) | 28 条随机 vs 28 条定向短纠错片段的 A/B 设计 |
| [数据构成规范](docs/dataset-composition.md) | 完整 episode / 短纠错片段定义、三轮数据和逐条清单 |
| [Episode manifests](manifests/README.md) | v3 / v4 / v5 逐条 episode 类型、来源、起始状态和帧数 |
| [Smoke Test 与控制循环](docs/smoke-test.md) | smoke test、控制循环、软件 smoke test 和延迟说明 |
| [下一步路线](docs/roadmap.md) | 统计、失败模式、泛化和自动化计划 |
| [项目指南](docs/project-guide.md) | 项目概述、关键模块、使用步骤、常见问题和边界 |
| [回归报告](docs/regression_v4_to_v5.md) | v4 → v5 回归对比和场景指纹校验 |
| [测试报告 PDF](docs/SO101_test_report.pdf) | 7 页测试报告，含环境、用例、失败模式、缺陷和风险清单 |
| [成功抓取视频](docs/media/v5_grasp_success_20261220.mp4) | v5 模型完整抓取投放成功 rollout |
| [标定说明](configs/calibration/README.md) | SO-101 主从臂标定示例和恢复方法 |
| [训练说明](scripts/train/README.md) | LeRobot CLI 训练配置和说明 |

## 模型路线

| 路线 | 状态 | 说明 |
|---|---|---|
| ACT | 主线 | 51.6M 参数，chunk size 100，用于主要真机实验 |
| SmolVLA | 对照 | 450M 微调版，用于低成本硬件上的模型规模和延迟对比 |
| 失败驱动数据选择 | 初步证据 | 定向 DAgger 34 条把成功率从 0% 提升到 60%；尚未做等量对照 |
| 第三轮定向纠错 | 计划 | 重点覆盖夹紧后保持和投放点对齐 |

## 仓库结构

```text
.
├── README.md
├── README.en.md
├── requirements.txt
├── LICENSE
├── configs/
│   ├── README.md
│   └── calibration/
├── scripts/
│   ├── calibrate/
│   ├── collect/
│   ├── deploy/
│   ├── eval/
│   └── train/
│       ├── README.md
│       └── plot_training.py
├── notebooks/
│   └── README.md
├── manifests/
│   ├── README.md
│   ├── so101_v3_episodes.csv
│   ├── so101_v4_episodes.csv
│   └── so101_v5_episodes.csv
└── docs/
    ├── project-report.md
    ├── dataset-composition.md
    ├── data-collection-protocol.md
    ├── collect-log.md
    ├── experiment-log.md
    ├── smoke-test.md
    ├── roadmap.md
    ├── project-guide.md
    ├── training.md
    ├── ab-experiment.md
    ├── regression_v4_to_v5.md
    ├── media/
    │   └── v5_grasp_success_20261220.mp4
    └── SO101_test_report.pdf
```

## 硬件和软件

- SO-101 从臂（6 自由度）+ SO-101 主臂，用于遥操作采集。
- 两个 OV2720 相机：前置和腕部，640×480@30fps，MJPG。
- LeRobot 0.7.0，ACT 策略（51.6M 参数，chunk size 100），PyTorch。
- 本地推理：ACT 每步约 28 ms。
- 该机器人**没有硬件急停**。`scripts/deploy/safe_deploy.py` 提供软件安全门控（关节限位、单步 12° 限幅、NaN 检查、场景检查），但不是经过认证的安全系统。

## 快速开始

使用 Python 3.12 和干净环境：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

在仓库根目录创建相机软链接。设备路径替换为 `ls -l /dev/v4l/by-path/` 中实际的 by-path 设备：

```bash
ln -s /dev/v4l/by-path/<front-camera-device> camera-front
ln -s /dev/v4l/by-path/<wrist-camera-device> camera-wrist
```

部分脚本的默认数据集和 checkpoint 名称使用了私有 Hugging Face 命名空间（`Triz1/...`）和本地训练路径（`outputs/train/...`）。需替换为实际值。数据集和模型权重不在公开仓库中。

示例命令：

```bash
# 相机标定
python scripts/calibrate/auto_calib.py --cam front --seconds 90

# 方块对位
python scripts/deploy/align-cube.py

# 在线评测
python scripts/eval/eval_live.py --ckpt <policy-dir> --dataset <dataset-repo> --n 20

# 先做不运动的 smoke test
python scripts/deploy/safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --smoke-test

# 真机部署
python scripts/deploy/safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --home --check-cube

# DAgger 采集（键盘：c = 切换纠错，q = 退出）
python scripts/collect/dagger_v2.py --keys --ckpt <policy-dir> --ref-dataset <dataset-repo> --out <new-dataset-repo>

# 版本回归
python scripts/eval/regress.py run --ckpt <policy-dir> --label v5 --n 20 --seconds 25
python scripts/eval/regress.py compare --base v4 --cand v5

# 生成测试报告
python scripts/eval/make_test_report.py
```

也可以使用示例脚本：

```bash
./scripts/deploy/run-v4.sh
./scripts/collect/run-dagger-v2.sh
```

## 标定

`configs/calibration/` 是一对特定 SO-101 的 LeRobot 标定示例。标定与具体机器绑定：如果舵机重新装配或换了齿轮，使用前需要重新标定。JSON 只是参考示例，不是通用标定。

## 边界

- 单任务、固定场景、单物体、两个相机视角、低成本硬件。
- n=20 适合版本间相对比较，不足以支撑高精度绝对指标；要拿到约 ±10% 的精度，需要 n≥90。
- 不声称开放世界泛化、多物体操作、语言指令控制、sim-to-real 迁移或长时间连续运行稳定性。
- 每次测试之间需要人工复位方块。
- 这不是量产部署，也不是 SOTA；不声称模仿学习一定优于传统控制。
- 报告里的 60% 是操作者根据录像目视判定的；自动成功判定在这个场景下还不够可靠（D8）。

## 下一步

1. 将评测样本扩大到 n≥90。
2. 在相同示教预算下比较随机采样和失败驱动采样。
3. 针对夹持稳定性做第三轮定向纠错。
4. 增加物体位置、光照、背景和相机视角变化测试。
5. 改进自动成功判定，并在第二个操作任务上验证数据闭环。
6. 上传成功 / 失败 rollout 视频和 live smoke test 延迟记录。

## 许可证

MIT，见 `LICENSE`。
