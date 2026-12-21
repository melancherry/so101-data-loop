# SO-101 Failure-Driven Data Loop

[中文](README.md) | English

Real-robot code for the SO-101 imitation-learning project: teleoperation data, ACT / SmolVLA deployment, DAgger collection, version regression, and experiment documentation.

This repository is the code companion to the portfolio page. It contains code, reports, and the successful rollout video. Raw datasets and model weights are hosted on Hugging Face, not in this repository.

- Dataset: [Triz1/so101_v5](https://huggingface.co/datasets/Triz1/so101_v5)
- Model: [Triz1/act_so101_v5](https://huggingface.co/Triz1/act_so101_v5)

## Project Goal

Build a real imitation-learning loop on a low-cost SO-101 arm:

```text
teleoperation -> dataset -> training -> checkpoint -> inference -> rollout -> evaluation
```

The task is to grasp a yellow cube and place it into a paper box. The project focuses on making policy improvement measurable and reproducible: fixed scene baseline, failure taxonomy, targeted demonstrations, and version regression.

## Results

| Run | Data composition | Task success | 95% Wilson CI |
|---|---|---:|---:|
| v3 | 120 full episodes | 0% (0/10) | 0-28% |
| v4 | 120 full + 28 short correction segments | 0% (0/10) | 0-28% |
| v5 | 121 full + 61 short correction segments | 60% (12/20) | 39-78% |

- Dataset: 182 records = 121 full episodes + 61 short correction segments; 88,126 frames (76,362 full + 11,764 segments), 30 fps, two camera views.
- Composition and per-episode manifests: [docs/dataset-composition.md](docs/dataset-composition.md), [manifests/](manifests/README.md).
- Failure modes: grasp miss ~25%, drop during transport ~25%, placement offset ~30%, timeout ~20%.
- Scene sensitivity: 60% in the fixed baseline; 0% after the camera moved forward by about 30% (n=20).
- Eight defects (D1-D8) are documented in the report.
- Model comparison: ACT 51.6M / 28 ms; SmolVLA fine-tuned route 450M / 209 ms.
- The reported 60% used operator visual judgment; automatic success detection was unreliable in this scene (D8).

## Project Materials

| Document | Purpose |
|---|---|
| [Project report](docs/project-report.md) | Full narrative: motivation, system, data, model, evaluation, results, and next steps |
| [Data collection protocol](docs/data-collection-protocol.md) | Task definition, hardware, data format, episode semantics, DAgger flow, and quality checks |
| [Collection and experiment log](docs/collect-log.md) | Chronological record of data versions, evaluation, regression, and decisions |
| [Experiment log](docs/experiment-log.md) | v3 / v4 / v5 data iterations, failure modes, scene drift, and video evidence checklist |
| [Training and checkpoint sweep](docs/training.md) | Training budget, checkpoint saving, and evaluation method |
| [Equal-budget A/B experiment](docs/ab-experiment.md) | 28 random vs 28 targeted short-correction segments design |
| [Dataset composition](docs/dataset-composition.md) | Full-episode vs short-segment definitions and per-version counts |
| [Episode manifests](manifests/README.md) | Per-episode type, source, start state, and frame count for v3/v4/v5 |
| [Smoke test and control loop](docs/smoke-test.md) | Smoke test, control loop, no-motion smoke test, and latency notes |
| [Roadmap](docs/roadmap.md) | Statistics, failure modes, generalization, and automation plan |
| [Project guide](docs/project-guide.md) | Project overview, key modules, workflow, FAQ, and boundaries |
| [Regression report](docs/regression_v4_to_v5.md) | v4-to-v5 regression comparison and scene fingerprint check |
| [Test report PDF](docs/SO101_test_report.pdf) | 7-page report with environment, test cases, failure modes, defects, and risks |
| [Successful grasp video](docs/media/v5_grasp_success_20261220.mp4) | Full successful rollout of the v5 model |
| [Calibration note](configs/calibration/README.md) | SO-101 leader/follower calibration examples and restore steps |
| [Training note](scripts/train/README.md) | LeRobot CLI training configuration and notes |

## Model Routes

| Route | Status | Notes |
|---|---|---|
| ACT | Main | 51.6M parameters, chunk size 100, used for the main real-robot experiments |
| SmolVLA | Comparison | 450M fine-tuned route, used for model size and latency comparison on low-cost hardware |
| Failure-driven data selection | Preliminary evidence | 34 targeted DAgger corrections moved success from 0% to 60%; no equal-budget control yet |
| Third targeted round | Planned | Focus on grip hold and placement alignment |

## Repository Structure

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

## Hardware and Software

- SO-101 follower (6-DoF) + SO-101 leader for teleoperation.
- Two OV2720 cameras: front and wrist, 640x480@30fps, MJPG.
- LeRobot 0.7.0, ACT policy (51.6M parameters, chunk size 100), PyTorch.
- Local inference: about 28 ms per ACT step.
- The robot has **no hardware emergency stop**. `scripts/deploy/safe_deploy.py` provides a software safety gate (joint limits, 12-degree single-step limit, NaN checks, scene check), but it is not a certified safety system.

## Quickstart

Use Python 3.12 and a clean environment:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create the camera links at the repository root. Replace the device paths with the actual by-path devices from `ls -l /dev/v4l/by-path/`:

```bash
ln -s /dev/v4l/by-path/<front-camera-device> camera-front
ln -s /dev/v4l/by-path/<wrist-camera-device> camera-wrist
```

Several scripts use a private Hugging Face namespace (`Triz1/...`) and local training paths (`outputs/train/...`) as defaults. Replace them with actual values. The dataset and model weights are not included in this repository.

Example commands:

```bash
# Camera calibration
python scripts/calibrate/auto_calib.py --cam front --seconds 90

# Cube placement guide
python scripts/deploy/align-cube.py

# Online evaluation
python scripts/eval/eval_live.py --ckpt <policy-dir> --dataset <dataset-repo> --n 20

# Run a no-motion smoke test first
python scripts/deploy/safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --smoke-test

# Real deployment
python scripts/deploy/safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --home --check-cube

# DAgger collection (keyboard: c = toggle correction, q = quit)
python scripts/collect/dagger_v2.py --keys --ckpt <policy-dir> --ref-dataset <dataset-repo> --out <new-dataset-repo>

# Version regression
python scripts/eval/regress.py run --ckpt <policy-dir> --label v5 --n 20 --seconds 25
python scripts/eval/regress.py compare --base v4 --cand v5

# Generate the test report
python scripts/eval/make_test_report.py
```

Example workflows:

```bash
./scripts/deploy/run-v4.sh
./scripts/collect/run-dagger-v2.sh
```

## Calibration

`configs/calibration/` contains example LeRobot calibration files for a specific SO-101 pair. Calibration is machine-specific: if servos are reassembled or gears are changed, recalibrate before using it. The JSON files are reference examples, not universal calibration.

## Boundary

- Single task, fixed scene, one object, two camera views, low-cost hardware.
- n=20 is useful for version-to-version comparison but is not a high-precision absolute claim. n>=90 is needed for roughly +/-10% precision.
- No claim of open-world generalization, multi-object manipulation, language-conditioned control, sim-to-real transfer, or long-run stability.
- The robot required manual object reset between trials.
- This is **not production deployment** and **not SOTA**. It does not claim imitation learning is universally better than traditional control.
- The report's 60% result was judged by an operator from recorded frames; automatic success detection was not reliable enough (D8).

## Next Steps

1. Increase evaluation sample size to n>=90.
2. Compare random sampling and failure-driven sampling under the same demonstration budget.
3. Run a third targeted correction round for grip stability.
4. Add object position, lighting, background, and camera-view variations.
5. Improve automatic success detection and validate the data loop on a second manipulation task.
6. Upload success / failure rollout videos and live smoke test latency records.

## License

MIT. See `LICENSE`.
