# Oneirifact portable training source kit

Experimental synthetic RDTE only. This is a source-only composite of exact candidate blobs, not a released native Oneirifact feature or an approved trained model. See source-kit-pins.json and SHA256SUMS in the CI-produced archive. Base model weights and user data are not included. Acquisition, use and release approvals remain separate.

## Verify and install

Extract into a new local directory. From the kit root verify every SHA256SUMS entry using a trusted SHA-256 tool (Linux: sha256sum -c SHA256SUMS). Do not use global Python, modify system drivers, or install dependencies on a NAS appliance. Python 3.11 isolated virtual environments are the starting point. Install the appropriate official PyTorch 2.7.1 / torchvision 0.22.1 wheels for the explicitly selected backend, then requirements-vlm.txt. The top-level CPU pins were observed in prior public jobs; these are not transitive wheel-hash locks or native accelerator certifications. Choose a compatible driver/runtime locally before installing CUDA wheels. Use an existing approved Linux GPU environment for CUDA. For the MLX primitive witness use a separate native ARM64 environment and requirements-mlx-witness.txt. MLX-VLM is a separate, still unqualified pretrained-model backend; see LOCAL-RUN.md and use its explicit candidate verification flow.

## Reproduce the synthetic curriculum

All examples below run from the kit root using an activated appropriate environment. Choose an absolute WORK directory outside the source tree. Output paths must be new.

```sh
python research/structured_training/train.py export --out "$WORK/dataset" --seed 37 --train 4096 --valid 512 --test 512
python research/structured_training/local_run.py --backend export-mlx --data "$WORK/dataset" --out "$WORK/mlx-data"
python research/structured_training/test_atomic_translation.py
python research/structured_training/test_feature_cache.py
```

CPU primitive witness:
```sh
python research/structured_training/train.py train --out "$WORK/primitive-cpu" --device cpu
```

Native Apple Metal primitive witness (use native MLX environment, same exported corpus):
```sh
python research/structured_training/mlx_witness.py --data "$WORK/dataset" --out "$WORK/metal" --device gpu
```

Single NVIDIA GPU pretrained LoRA smoke (only after explicit device and memory preflight):
```sh
python foundry/tools/intake_smolvlm.py acquire --out "$WORK/candidate"
python foundry/tools/intake_smolvlm.py verify --out "$WORK/candidate"
CUDA_VISIBLE_DEVICES=0 python research/structured_training/local_run.py --backend cuda --candidate "$WORK/candidate" --foundry "$PWD/foundry" --data "$WORK/dataset" --out "$WORK/cuda-lora" --steps 24
```

The acquisition step is an explicit network operation. No automatic weight downloads, paid fallback, or alternate model selection. Actual LoRA training can pass smoke yet fail generated-program quality. Do not treat the public CPU LoRA results as CUDA/QLoRA qualification. For two GPUs, qualify each separately first.

Frozen-feature typed head (same exact candidate; use a new output directory, keep the same cache directory across interruption; cache identity is environment-specific):
```sh
CUDA_VISIBLE_DEVICES=0 python research/structured_training/geometry_head.py --candidate "$WORK/candidate" --out "$WORK/feature-cuda" --cache "$WORK/feature-cache-cuda" --device cuda --seed 617 --train 32 --valid 8 --test 8 --epochs 24 --batch-size 4
```

If device or environment differs, cache keys intentionally differ. Do not alter metadata to force reuse. No cross-device numeric equivalence is assumed. The portable kit does not include recovered feature caches.

Separate-process exact CPU checkpoint continuation:
```sh
python research/structured_training/exact_resume.py train --steps 120 --out "$WORK/full"
python research/structured_training/exact_resume.py train --steps 47 --out "$WORK/partial"
python research/structured_training/exact_resume.py train --steps 120 --resume "$WORK/partial" --out "$WORK/resumed"
python research/structured_training/exact_resume.py compare --first "$WORK/full" --second "$WORK/resumed" --out "$WORK/resume-report.json"
```

Schematic articulated morphology cross-style experiment:
```sh
python research/structured_training/articulation_witness.py --out "$WORK/articulation" --seed 103
```

## Acceptance boundary

Capture actual device identity, runtime/package versions, memory, step/batch timing, source commit, dataset/model manifests, trained weights and independently checked held-out quality. Preserve failed experiments. Native Apple hosted CPU/Metal primitive training, exact CPU resume, atomic translation, and bounded LoRA smoke have separately recorded evidence. Full native pretrained MLX/CUDA, CUDA exact resume, larger model quality, real images/video, human anatomy, native procedural graph bridge, and cross-style generalization remain unqualified. This kit is a reproducible bring-up vehicle, not proof of those capabilities.
