# SO-101 Failure-Driven Data Loop

Real-robot code for the SO-101 imitation-learning project: teleoperation data, ACT / SmolVLA deployment, DAgger collection, and version regression.

This repository is the code companion to the portfolio page. It contains code and reports, but **not** raw datasets, model weights, training outputs, or videos.

## Results

| Run | Data | Task success | 95% Wilson CI |
|---|---|---:|---:|
| v3 | 120 episodes | 0% (0/10) | 0-28% |
| v4 | +28 random DAgger corrections | 0% (0/10) | 0-28% |
| v5 | +34 targeted DAgger corrections | 60% (12/20) | 39-78% |

- Dataset: 182 episodes / 88,126 frames, 30 fps, two camera views.
- Failure modes: grasp miss ~25%, drop during transport ~25%, placement offset ~30%, timeout ~20%.
- Scene sensitivity: 60% in the fixed baseline; 0% after the camera moved forward by about 30% (n=20).
- Eight defects (D1-D8) are documented in the report, including scene drift, camera device swap, master-arm hold drift, chunk-boundary jump, and unreliable automatic success detection.
- Model comparison: ACT 51.6M / 28 ms; SmolVLA fine-tuned route 450M / 209 ms (low-cost hardware comparison).
- The reported 60% used operator visual judgment; automatic success detection was unreliable in this scene (D8).

## What is in this repository

```text
.
├── safe_deploy.py          # ACT deployment with software safety gate
├── safe_deploy_vla.py      # SmolVLA deployment with safety gate
├── eval_live.py            # online evaluation with frame capture
├── dagger_v2.py            # DAgger correction collection
├── regress.py              # version regression, dHash scene fingerprint, Wilson CI
├── measure_progress.py     # intermediate metrics: approach / grasp initiation
├── auto_calib.py           # chessboard camera calibration
├── align-cube.py           # cube placement guide
├── make_test_report.py     # generate the DOCX test report
├── run-v4.sh               # example deployment workflow
├── run-dagger-v2.sh        # example DAgger workflow
├── calibration/            # SO-101 leader/follower calibration examples
├── docs/
│   ├── regression_v4_to_v5.md
│   └── SO101_test_report.pdf
├── requirements.txt
├── LICENSE
└── .gitignore
```

## Hardware and software

- SO-101 follower (6-DoF) + SO-101 leader for teleoperation.
- Two OV2720 cameras: front and wrist, 640x480@30fps, MJPG.
- LeRobot 0.7.0, ACT policy (51.6M parameters, chunk size 100), PyTorch.
- Local inference: about 28 ms per ACT step.
- The robot has **no hardware emergency stop**. `safe_deploy.py` provides a software safety gate (joint limits, 12-degree single-step limit, NaN checks, scene check), but it is not a certified safety system.

## Quickstart

Use Python 3.12 and a clean environment:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create the camera links on your machine. Replace the device paths with the actual by-path devices from `ls -l /dev/v4l/by-path/`:

```bash
ln -s /dev/v4l/by-path/<front-camera-device> camera-front
ln -s /dev/v4l/by-path/<wrist-camera-device> camera-wrist
```

The default dataset and checkpoint names in several scripts use the author's private Hugging Face namespace (`Triz1/...`) and local training paths (`outputs/train/...`). Replace them with your own values. The dataset and model weights are not included in this repository.

Example commands:

```bash
# Online evaluation
python eval_live.py --ckpt <policy-dir> --dataset <dataset-repo> --n 20

# Dry-run the deployment safety gate first
python safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --dry-run

# Real deployment
python safe_deploy.py --ckpt <policy-dir> --dataset <dataset-repo> --home --check-cube

# DAgger collection (keyboard: c = toggle correction, q = quit)
python dagger_v2.py --keys --ckpt <policy-dir> --ref-dataset <dataset-repo> --out <new-dataset-repo>

# Version regression
python regress.py run --ckpt <policy-dir> --label v5 --n 20 --seconds 25
python regress.py compare --base v4 --cand v5

# Generate the test report
python make_test_report.py
```

## Calibration

`calibration/` contains example LeRobot calibration files for a specific SO-101 pair. Calibration is machine-specific: if servos are reassembled or gears are changed, recalibrate before using it. The JSON files are reference examples, not universal calibration.

## Boundary

- Single task, fixed scene, one object, two camera views, low-cost hardware.
- n=20 is useful for version-to-version comparison but is not a high-precision absolute claim. n>=90 is needed for roughly +/-10% precision.
- No claim of open-world generalization, multi-object manipulation, language-conditioned control, sim-to-real transfer, or long-run stability.
- The robot required manual object reset between trials.
- This is **not production deployment** and **not SOTA**. It does not claim imitation learning is universally better than traditional control.
- The report's 60% result was judged by an operator from recorded frames; automatic success detection was not reliable enough (D8).

## License

MIT. See `LICENSE`.
