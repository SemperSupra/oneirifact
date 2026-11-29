# Wave 3 — bounded sovereign-readiness methodology
This is an external source-safe bootstrap workcell, not Oneirifact product/Foundry/CharacterPack source. Use a standard free public runner, original synthetic controls, and the exact Wave 2 admitted depth test archive. No local media, private source, private CI, publication, or implicit backend fallback.

## Independent jobs
L: actual Linux x86_64 CPython 3.12 depth CPU runtime; retrieve exact observed Wave2 dependencies, download wheels from PyPI or official CPU Torch index, hash exact wheels and verify names/versions, install into fresh environment using --no-index --require-hashes, pip check, exact model/config/processor hashes, altered config/wheel and missing weight controls, fixed bounded worker + timeout/reap negative control. Actual offline model replay on prior original image; not a network sandbox, not native local hardware qualification. Outputs source/lock/receipts only, no donor binary or weight redistribution.
F: 5 calibrated views of two fresh original objects, 6th camera held; compare silhouette hull, ideal depth carving, calibrated learned depth with known masks, GrabCut + learned depth, CSG fitting to fused proposal. Known calibration, reference-derived coarse boxes and sparse observed depth anchors explicitly assumed. Reference volume and held camera used only for post-freeze evaluation. A surface/hull representation is not proof of hidden geometry. Keep failed candidates and source fallback.
K: fresh nonperiodic move/pause/reverse/turn coded H/A/P/M tracks, entire time blocks and terminal frames held, model/period candidate selection only on discovery pseudo-gaps. Compare clamped linear/PCHIP, bounded endpoint velocity, constrained shared lengths and periodic challengers; no actual period given. Retain joint and held-view errors, empirical uncertainty-band diagnostic, GLBs and synchronized replay.

## Sovereign staging and execution
The workflow is the exact reproducible acquisition recipe. Copy **only reviewed inputs** into an authorized local cache; pin model directory names and exact model, config, processor and card hashes in model-lock.json. For Linux CPython 3.12 x86_64, use the emitted wheel-lock.json and requirements-hashed.txt; stage exactly those filenames and hashes from the specified publisher indexes. Run:
```
python experiments/inverse-wave3/offline_kit.py verify MODEL_DIR WAVE2_ARCHIVE RECEIPT_DIR --wheels WHEEL_DIR
python3.12 -m venv .local/recovery-depth
.local/recovery-depth/bin/python -m pip install --no-index --find-links WHEEL_DIR --require-hashes -r RECEIPT_DIR/requirements-hashed.txt
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .local/recovery-depth/bin/python experiments/inverse-wave3/offline_kit.py worker MODEL_DIR WAVE2_ARCHIVE RECEIPT_DIR
```
Replay only uses the immutable Wave2 original synthetic input (SHA in source). For actual local privacy-bound input, a separately admitted caller/worker interface, resource/cancellation and source/evidence policy remains required. Mac ARM and CUDA wheels and device parity must be qualified separately; MPS segmentation parity is held; don't use these x86 wheels on Apple Silicon. Offline flags are not network isolation. The next independent wave should add platform lock portability, actual admitted real RGB-D input and irregular/object/branch recognition; do not duplicate the existing native journal.
