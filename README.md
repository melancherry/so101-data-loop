# SO-101 失败驱动数据闭环

[English](README.en.md) | 中文

本仓库是 SO-101 模仿学习项目的真机代码，包含遥操作数据、ACT / SmolVLA 部署、DAgger 采集和版本回归。

本仓库也是作品集页面的配套代码仓库，包含代码和报告，但**不包含**原始数据集、模型权重、训练产物或视频。

## 结果

| 轮次 | 数据 | 任务成功率 | 95% Wilson 置信区间 |
|---|---|---:|---:|
| v3 | 120 集 | 0%（0/10） | 0–28% |
| v4 | +28 条随机 DAgger 纠错 | 0%（0/10） | 0–28% |
| v5 | +34 条定向 DAgger 纠错 | 60%（12/20） | 39–78% |

- 数据集：182 集 / 88,126 帧，30 fps，双相机视角。
- 失败模式：夹空约 25%，搬运中掉落约 25%，投放偏移约 30%，超时未完成约 20%。
- 场景敏感度：固定基线 60%；相机前移约 30% 后 0%（n=20）。
- 报告记录了 8 类缺陷（D1–D8），包括场景漂移、相机设备号互换、主臂保持时从臂下垂、chunk 边界动作跳变、自动成功判定不可靠。
- 模型对比：ACT 51.6M / 28 ms；SmolVLA 微调版 450M / 209 ms（低成本硬件对比）。
- 报告中的 60% 由操作者目视判定；该场景下自动成功判定不可靠（D8）。

## 仓库里有什么

```text
.
├── safe_deploy.py          # 带软件安全门控的 ACT 部署
├── safe_deploy_vla.py      # 带安全门控的 SmolVLA 部署
├── eval_live.py            # 在线评测并保存画面
├── dagger_v2.py            # DAgger 纠错采集
├── regress.py              # 版本回归、dHash 场景指纹、Wilson 置信区间
├── measure_progress.py     # 中间指标：接近率 / 夹取发起率
├── auto_calib.py           # 棋盘格相机标定
├── align-cube.py           # 方块对位引导
├── make_test_report.py     # 生成 DOCX 测试报告
├── run-v4.sh               # 部署示例脚本
├── run-dagger-v2.sh        # DAgger 示例脚本
├── calibration/            # SO-101 主从臂标定示例
├── docs/
│   ├── regression_v4_to_v5.md
│   └── SO101_test_report.pdf
├── requirements.txt
├── LICENSE
└── .gitignore
```

## 硬件和软件

- SO-101 从臂（6 自由度）+ SO-101 主臂，用于遥操作采集。
- 两个 OV2720 相机：前置和腕部，640×480@30fps，MJPG。
- LeRobot 0.7.0，ACT 策略（51.6M 参数，chunk size 100），PyTorch。
- 本地推理：ACT 每步约 28 ms。
- 该机器人**没有硬件急停**。`safe_deploy.py` 提供软件安全门控（关节限位、单步 12° 限幅、NaN 检查、场景检查），但不是经过认证的安全系统。

## 快速开始

使用 Python 3.12 和干净环境：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

在目标机器上创建相机软链接。设备路径替换为 `ls -l /dev/v4l/by-path/` 中实际的 by-path 设备：

```bash
ln -s /dev/v4l/by-path/<front-camera-device> camera-front
ln -s /dev/v4l/by-path/<wrist-camera-device> camera-wrist
```

部分脚本的默认数据集和 checkpoint 名称使用了私有 Hugging Face 命名空间（`Triz1/...`）和本地训练路径（`outputs/train/...`）。需替换为实际值。数据集和模型权重不在本仓库中。

示例命令：

```bash
# 在线评测
python eval_live.py --ckpt <policy-dir> --dataset <dataset-repo> --n 20

# 先 dry-run 部署安全门控
python safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --dry-run

# 真机部署
python safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --home --check-cube

# DAgger 采集（键盘：c = 切换纠错，q = 退出）
python dagger_v2.py --keys --ckpt <policy-dir> --ref-dataset <dataset-repo> --out <new-dataset-repo>

# 版本回归
python regress.py run --ckpt <policy-dir> --label v5 --n 20 --seconds 25
python regress.py compare --base v4 --cand v5

# 生成测试报告
python make_test_report.py
```

## 标定

`calibration/` 是一对特定 SO-101 的 LeRobot 标定示例。标定与具体机器绑定：如果舵机重新装配或换了齿轮，使用前需要重新标定。这些 JSON 只是参考示例，不是通用标定。

## 边界

- 单任务、固定场景、单物体、两个相机视角、低成本硬件。
- n=20 适合版本间相对比较，不足以支撑高精度绝对指标；要拿到约 ±10% 的精度，需要 n≥90。
- 不声称开放世界泛化、多物体操作、语言指令控制、sim-to-real 迁移或长时间连续运行稳定性。
- 每次测试之间需要人工复位方块。
- 这不是量产部署，也不是 SOTA；不声称模仿学习一定优于传统控制。
- 报告里的 60% 是操作者根据录像目视判定的；自动成功判定在这个场景下还不够可靠（D8）。

## 许可证

MIT，见 `LICENSE`。
