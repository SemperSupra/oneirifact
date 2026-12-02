# Structured visual-to-program RDTE: local bring-up

Experimental synthetic single-primitive witness, not a released native modeling feature.
Use Python 3.11 in separate environments. All runs create new directories.
Never upload private images, private procedural source, or unpublished checkpoints to public CI.

## Prerequisites and acquisition

Checkout this exact research branch/commit and Model Artifact Foundry
commit 5eecfbbc0070d401b5135425673414a57ec42bd3.
Use SSH Git or another already-authorized checkout method. Set FOUNDRY to the
absolute path of that checkout, and WORK to an experiment directory outside
source control. Use a standard local virtual environment, no sudo.

```sh
mkdir -p "$WORK"
python3 "$FOUNDRY/tools/intake_smolvlm.py" acquire --out "$WORK/smolvlm"
python3 "$FOUNDRY/tools/intake_smolvlm.py" verify --out "$WORK/smolvlm"
```

Acquisition is the only explicit model-network operation; existing bytes are verified
and reused. Candidate-only; this is not approved Foundry OCI hydration/promotion.
Install Python packages in advance, record pip freeze and package hashes. Example
top-level pins (transitive lock and wheel hashes remain platform-specific):

```sh
python3 -m venv "$WORK/torch-env"
. "$WORK/torch-env/bin/activate"
# CPU: use --index-url https://download.pytorch.org/whl/cpu for these two.
# NVIDIA Linux: choose the official compatible CUDA wheel index after nvidia-smi.
# macOS: standard PyPI wheels.
python -m pip install torch==2.7.1 torchvision==0.22.1
python -m pip install numpy==2.2.6 Pillow==11.3.0 transformers==4.57.3 peft==0.18.0 accelerate==1.10.1
python -m pip freeze > "$WORK/torch-environment.txt"
python research/structured_training/train.py export --out "$WORK/dataset" --seed 37 --train 64 --valid 16 --test 16
```

## TrueNAS CUDA

Run as a non-root user in an existing GPU-capable Linux environment (VM/container
with explicitly assigned GPU or host environment approved by owner).
Do not modify NAS system Python or install a driver on the appliance.
Start with one GPU, not DDP; run the other GPU as an independent experiment.
Check nvidia-smi and available VRAM before choosing CUDA wheels.

```sh
CUDA_VISIBLE_DEVICES=0 python research/structured_training/local_run.py --backend cuda --candidate "$WORK/smolvlm" --foundry "$FOUNDRY" --data "$WORK/dataset" --out "$WORK/cuda-smoke" --steps 24
```

The PyTorch backend records peak allocated CUDA memory and validates exact
adapter replay. CPU qualification does not certify local CUDA compatibility.
Do not advance to larger models until memory, wall time and quality gates are measured.

## Apple Silicon

Use the identical PyTorch corpus/model with MPS if supported:
```sh
python research/structured_training/local_run.py --backend mps --candidate "$WORK/smolvlm" --foundry "$FOUNDRY" --data "$WORK/dataset" --out "$WORK/mps-smoke" --steps 24
```

Native MLX alternative (candidate compatibility unqualified, no silent fallback):
```sh
python3 -m venv "$WORK/mlx-env"
"$WORK/mlx-env/bin/python" -m pip install 'mlx-vlm[train]==0.8.2'
"$WORK/mlx-env/bin/python" -m pip freeze > "$WORK/mlx-environment.txt"
python research/structured_training/local_run.py --backend mlx --python "$WORK/mlx-env/bin/python" --candidate "$WORK/smolvlm" --foundry "$FOUNDRY" --data "$WORK/dataset" --out "$WORK/mlx-smoke" --steps 24
```

The MLX translator preserves source split membership and validates file hashes,
but MLX training and numerical parity require native hardware qualification.
The launcher labels MLX outputs trained-not-independently-evaluated, never passed.
If SmolVLM is unsupported by this MLX release, stop and qualify another Foundry
candidate rather than downloading a different model implicitly.

## Acceptance and scaling

Read report.json and predictions.json. Smoke gates and quality gates are different:
all smoke gates must pass; quality must exceed baseline and meet geometry/format
thresholds before any promotion. First witness analytic inverse mapping remains
the best approach to simple identifiable primitives. Compare learned and hybrid
approaches on complex occlusion/CSG before expanding to rigging or animation.
Record exact Git source, candidate/data manifests, adapter, environment, GPU
driver, peak memory, step duration and holdout outcomes. Preserve original
model/adapter separately; don't fuse/publish or auto-promote. Current checkpoint
reload is inference replay, not exact optimizer-state training continuation.
Full resume, QLoRA, native graph bridge, MLX independent replay and hardware
resource envelopes are explicitly unqualified.
