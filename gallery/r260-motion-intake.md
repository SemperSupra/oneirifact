# R260 native motion pack intake

`build_r260_motion_packs.py` assembles the three R260 v1 display packs from exact
local GitHub provider ZIPs. It does not download artifacts, change source rigs,
alter motions, run a new physics solver, or publish releases. The canonical
native producer remains the pinned Blender 5.2.4 public CPU workflow.

The input and output hashes identify each particular artifact and pack. The
versioned release tag alone does not establish platform-enforced immutability.

## Invocation

```sh
python gallery/build_r260_motion_packs.py \
  --inputs r260-motion-inputs.json \
  --archives provider-archives \
  --source-inputs r255-source-bind-inputs-v1.zip \
  --out normalized-r260
```

The output directory must not exist. `--only r260-swimming-strokes-v1` selects
one declared pack. `--ffmpeg` and `--ffprobe` can name explicit local executables;
Pillow and both executables are required. FFmpeg is used for independent decoding,
not to re-encode or replace any provider media.

The inputs file has this structure, with actual exact provider values:

```json
{
  "schema": "oneirifact.r260-motion-inputs/v1",
  "repository": "SemperSupra/oneirifact",
  "inputs": [{
    "pack_id": "r260-technique-exercise-v1",
    "archive": "r260-technique-exercise-native-46209762453-1.zip",
    "artifact_id": 15288927403,
    "archive_bytes": 1,
    "archive_sha256": "REPLACE_WITH_EXACT_64_HEX_PROVIDER_SHA256",
    "producer_head": "109cf737d66f8d2fdbcc87387694d3109d029c75",
    "producer_run_id": 46209762453,
    "packages": 3
  }]
}
```

The placeholder size and hash above deliberately cannot pass intake. The
provider metadata readback supplies those values. The source bind archive must
match `experiments/r255/source_input/input-lock.json` in full, including its
14,386,343-byte size and SHA-256. All 55 original source entries are checked
against the exact source manifest before any source comparison.

| Pack | Activities | Native durations |
| --- | --- | --- |
| `r260-technique-exercise-v1` | `push_up`, `push_up_fists`, `push_up_fingertips` | 4 s each |
| `r260-swimming-strokes-v1` | Front crawl, backstroke, breaststroke, butterfly | 4.8, 4.8, 5.6, 4.8 s |
| `r260-partner-contact-studies-v1` | Handshake, high-five, box handoff, shared carry, side-step dance approaches | 6, 4, 6, 6, 6 s |

## What intake verifies

The provider archive digest, byte count, safe nonduplicate regular-file paths,
ZIP CRC, complete inner manifest, exact run/head, group, package IDs, batch
receipt, original source restore receipt, asset references and source notices
must all agree. Reserved output filenames cannot collide with provider files.

For each visible actor, the independently read original source bind is compared
with the exported GLB. Logical accessor bytes and metadata must be identical for
every original attribute, all original indices, and inverse bind matrices.
Stride padding is excluded from this comparison; actual attribute bytes are
not resampled or rounded. All 163 original bone names, their order, hierarchy
and rest transforms must agree after the documented actor namespace prefix.
Each actor retains 13,380 vertices and 26,756 source triangles. Three complete
joint/weight sets, all 12 packed influence slots and a maximum of nine positive
influences are checked independently of the producer's preservation boolean.
Case, sex variant, stature and original shape metadata must match the pinned
source case. This proves source identity, not new morphology suitability.

The exact named activity has `round(duration × 24) + 1` endpoint-spanning keys,
with translation and rotation channels for every original joint. The producer
uses a nominal 24 Hz sampling rate; fractional-second clips use evenly spaced
keys including both endpoints. The intake checks those actual time values,
finite outputs, unit quaternions and LINEAR interpolation. Native observations
must include all keys. Every actor needs the independent full-weight CPU probes
at three authored keys and both saved-native and GLB-reimport probes at every
between-key midpoint plus first/middle/last. All reported corresponding-vertex
errors must meet the original 50 µm transport bound. A sparse QUICK receipt is
rejected even if it says transport PASS and has the correct overall duration.

The surface audit must reference the exact model, original decoded vertices and
source triangle indices, include every body and rigid prop, cover all declared
self, participant and body/object pairs at nine times, retain original method
controls, and agree with its actual triangle-pair lists and receipt summary.
Independent complete-weight NumPy replay evidence must include all body and
prop vertices and match the exact GLB within its original 1 nm numerical gate.
This checks the delivered evidence's consistency. The intake does not rerun
the Blender surface audit or reinterpret a crossing segment as penetration
depth. Source-rest crossings, source regions and original witnesses survive
unchanged in the original audit file.

Each preview is completely decoded locally. Its actual H.264 stream, dimensions,
cadence, frame count and duration must agree. The decoded middle frame must agree
with the retained native poster within the existing mean channel-error bound.
All five contact-sheet image crops are also compared against their exact
corresponding decoded frames, so matching dimensions alone cannot admit an
unrelated or reordered sheet.
All original producer pixel comparisons and encoder identity remain in evidence.
Video frames exclude the endpoint: `ceil(duration × 6)` frames at 6 fps. A
4.8-second native clip therefore has 29 preview frames; a 5.6-second clip has 34.
The preview duration is its actual frame count divided by six, so it can differ
slightly from the native duration.

## Dispositions and preservation

The original qualification dictionary is retained exactly. Transport PASS does
not change contact `FAIL_DIAGNOSTIC` or `HOLD_GEOMETRIC_PROXIMITY_ONLY`, realism
`HOLD_AUTHORED_KINEMATICS`, physics `NOT_SIMULATED`, or retarget
`NOT_APPLICABLE_ORIGINAL_AUTHORED_TARGETS`. The separately recorded technique
`NOT_ACCEPTED` is exposed as `technique_disposition`, in measured limits, and in
visible notes. It is not silently dropped because the provider catalog omitted
it from its qualification dictionary. All five partner titles retain the word
“approach”; the intake does not turn a visible air gap into a completed grip.

Every provider payload survives byte-for-byte. Original `catalog.json` is
renamed to `producer-catalog.json`; a separate normalized catalog is added.
Additional source-case preflight exports are retained as catalog evidence, with
their original receipts and scopes. They are not promoted into extra playable
packages or treated as independent contact acceptance. The normalized catalog
records exact artifact ID, run, producer head, provider archive hash and size;
it exposes the source-identity proof, original measured limits, and surface
audit references. Every packed entry is referenced under the existing strict
`motion_pack` catalog contract.

Each pack directory contains `data/`, its deterministic motion-pack ZIP,
`release-lock.json`, and `intake-receipt.json`. The output root contains combined
release-lock and intake receipts. Pack timestamps, ordering and compression
settings follow the existing `motion_pack` writer. Repacking identical inputs
in the same toolchain must produce the same SHA-256. Provider byte-preservation
receipts name every original path, its retained path, size and hash.

## Final canonical intake measured budget

Source head `109cf737d66f8d2fdbcc87387694d3109d029c75`, public native run
`46209762453`, produced these complete normalized additions:

| Pack | Original provider files | Restored files | Restored bytes |
| --- | ---: | ---: | ---: |
| Swimming strokes | 85 | 86 | 27,049,049 |
| Partner approaches | 97 | 98 | 68,352,554 |
| Push-up techniques | 88 | 89 | 52,471,299 |
| **Total** | **270** | **273** | **147,872,902** |

The largest added file is 5,461,704 bytes. The 12 added native studies, their
media, source-case preflight exports and complete original evidence explain the
site delivery expansion to 1,024 files / 768 MiB. The individual-file limit
remains 64 MiB at the site layer; these packs also satisfy the unchanged,
stricter 32 MiB per-file and 256 MiB per-pack limits. Site-wide totals remain a
separate final delivery gate. Nothing is omitted to fit the old site envelope.

## Focused negative controls

```sh
R260_INTAKE_INPUTS=/absolute/r260-motion-inputs.json \
R260_INTAKE_ARCHIVES=/absolute/provider-archives \
R260_SOURCE_INPUTS=/absolute/r255-source-bind-inputs-v1.zip \
python -m unittest discover -s gallery -p test_r260_motion_intake.py -v
```

Six small checks run without native payloads; seventeen controls require the exact
local canonical inputs. They exercise real ninth-influence mutation, original
index and inverse-bind mutation, changed hierarchy, missing influence set,
sparse channels, QUICK receipt, a removed midpoint probe, wrong named duration,
false contact/realism/technique acceptance, wrong provider identity, dropped
body/object pairs, changed surface counts/model hash, preview frame mismatch, and
an actual incorrect contact-sheet crop compared with independently decoded video.
The real uncorrupted native source and audit evidence provide the positive
control. Tests never edit the provider archives or original source bind ZIP.

## Selected corrected native source

The versioned display inputs select producer head `588996b0497f00b79dd4d9fa5979daf32d249768`, public Blender 5.2.4 run `46212017060`. The complete final addition preserves 274 files / 171,852,539 bytes, including the 25,889,294-byte same-runtime surface-refinement counterexample report. Both complete builds and all 23 actual corruption controls passed before publication.

Only the fist and breaststroke GLBs differ from the first canonical native run; the other ten remain byte-identical. The fist's nine-sample same-hand crossings fall from 8,971 to 1,552; the breaststroke's targeted hand/head/arm crossings fall from 9,227 to zero. Breaststroke still has 1,999 other self crossings and 42 scene-marker crossings over those samples. All twelve products retain failed contact and held realism/technique labels. Full provider and original failure evidence remain preserved.

The static delivery envelope is 1,024 files and 768 MiB total, with the existing 64 MiB per-file and 1 MiB manifest bounds unchanged. This accommodates the entire native evidence addition instead of removing failure reports to fit the former envelope. The original delivery corruption/size/origin/MIME controls remain required.
