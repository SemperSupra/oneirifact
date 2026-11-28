# Parametric body and motion bridge

`site/human/parametric-human.js` adds a derived runtime adapter around the pinned
public R237 morphology release. The original release evaluator and its 32 basis
arrays stay unchanged. The adapter returns a new motion instance and a receipt;
the original GLB, source actor metadata, topology and full skin weights stay intact.

## Browser API

```js
import {
  preset, transition, keys, bounds, parseHumanDesign, loadParametricBasis,
  retargetMotionModel, serializeParametricGLB, DESIGN_STORAGE_KEY
} from '../human/parametric-human.js';

const design = preset('female');
design.shape.common.height_m = 1.72;
design.shape.regional.shoulder = 0.8;
// Anatomical configuration is an explicit independent choice.
design.shape.anatomical_configuration = 'female_reference';
parseHumanDesign(design);
const {model, receipt} = await retargetMotionModel(originalModel, design, {
  actorIndex: 0,
  basis: await loadParametricBasis(),
  preservePoseOverrides: true
});
const bytes = serializeParametricGLB(model);
```

For a paired activity, call `retargetMotionActors(original, designs, options)`.
`designs` is a nonempty array of `{actorIndex, design}` with unique actor indexes;
`options` accepts the same `basis` and `preservePoseOverrides` values. The result is
`{model, receipts, receipt}`. Each actor is independently derived from the untouched
original, then only that actor's joint rest, skin geometry, inverse binds and
animation tracks are combined. Input order does not affect the result. A single
entry returns the same model and receipt as `retargetMotionModel()` plus a
one-element `receipts` array. Multiple entries use an aggregate receipt with
`actor_receipts`, `actor_indexes` and an aggregate design hash, and expose exact
validated designs through `model.parametricDesigns` (a Map keyed by actor index).

`preset()` returns the exact `oneirifact.shared-human-design/v1` document with
`mode`, `gender`, `presentation`, `linked`, and `shape`. The nested shape has schema
`oneirifact.shared-adult-morphology/v1`, `common`, `appearance_mix`, `regional`, and
`anatomical_configuration`. Exported `bounds` gives every supported common range;
exported `keys` gives the eleven regional controls, each in `[0, 1]`. Use
`transition()` for mode/gender/presentation changes so the original explicit
authoring policy remains valid. Appearance interpolation does not infer organs,
anatomical configuration, or gender.

Body Shape Studio's **Use this design in Motion** button validates its current
form, stores the exact design JSON at `oneirifact-human-design-v1`, and opens
`../motion/?design=local`. A receiving view must call `parseHumanDesign()` before
using storage or a saved JSON file. `parseHumanDesign()` rejects unknown fields,
unsupported configurations, nonfinite values, out-of-range controls, and input
larger than 64 KiB. A new preset is an editable starting design; it is not a claim
that every motion actor was generated with those settings.

Where a producer receipt explicitly records uniform stature adaptation, its
`case.source.source_spec` plus `case.morphology.stature_m` supplies the original
shape and stated height adaptation. Catalog sex/stature labels alone do not
reconstruct regional settings. Reset should restore the original motion model.
Reapplying a design must also start from that original; accumulated retargets
are rejected.

## Geometry, rig and motion behavior

Basis loading verifies the byte count and SHA-256 of all three R237 assets. The
private validated basis includes 19,158 source/helper vertices, 13,380 visible
vertices, 26,756 triangles and 163 bone definitions. `evaluateHumanShape()` exposes
the complete post-morph helper coordinates, neutral visible coordinates, all joint
heads, and the legacy spine-posed visible output without changing the equations.

Retargeting checks exact face order, joint identity and hierarchy, and all 40,156
positive source weights across three four-slot sets (maximum nine nonzero
influences). It refits all 163 joint heads from the actual helper vertices,
preserves original neutral joint orientations and roll, derives new local
translations, and rebuilds inverse bind matrices. Source animation rotations and
timing remain intact, with an explicit additional five-joint spine posture offset
if requested. Local bone translations must be constant within the documented
source tolerance. Animated bone scale and animated body-mesh transforms are held
as unsupported rather than silently discarded.

Root travel scales by the ratio of mean left/right hip-knee-ankle path length.
Every clip retains its exact initial world X/Z anchor; horizontal travel scales
from that anchor. Vertical displacement scales relative to the refitted rest
root. This preserves authored paired placement at clip start. The unselected
actor retains its original geometry and animation.

Shoes remain attached with their original geometry and are explicitly marked
unfitted to the new body. Independently animated props retain their original
tracks, geometry and timing; the receipt records them as preserved without a
remap. Neither policy establishes valid foot fit or interaction after morphology
changes. The model's `poseOverrides` can be preserved or explicitly reset, and the
current `detailReceipt` is retained when preserving them. Anatomical layers must
be rebound to the derived rig before display.

`serializeParametricGLB()` writes a self-contained derived GLB containing the
refitted rig, complete weights, target body, all original clips and unchanged
scene geometry. Explicit local quaternion pose controls are baked into rest and
animation rotations. The receipt and baked-control list are embedded in extras.
The original GLB remains separately available. `serializeMotionGLB()` provides the same full-influence writer for unmodified source actors without inventing a parametric receipt.

`serializeAnatomyMotionGLB()` in `site/human/anatomy-export.js` adds the currently selected anatomical parts as separate named nodes sharing the existing skins. It preserves body-relative coordinates and embeds each source ID, actor, system membership, attachment and binding receipt. The selected exterior mode is represented by geometry inclusion and alpha material. Current anatomical eye direction/materials and explicit facial/hand/toe masks are included; all clips and rigid scene context remain present. The UI prepares this larger file only when requested and invalidates it after the display or detail configuration changes.

## Evidence and limits

Run after the standard pinned asset restoration:

```sh
node tests/qualify_parametric_human.mjs site /tmp/parametric-evidence
```

The gate independently compares every visible component to the original release
evaluator for 32 neutral basis cases and three nonzero spine postures. It checks
actual motion packages for input immutability, static source-pose reconstruction,
bone-length stability, original horizontal scene anchors, unchanged unselected
actors, preserved animated props, and derived GLB readback. Deliberate corruptions
exercise basis identity, design schema, topology, the ninth influence, animated
nonroot translation, nonrigid binding and unsupported body-mesh transforms.
Runtime pose controls receive separate add/rest-relative export roundtrip checks.

Passing those checks qualifies mathematical transport. Contact, reach, balance,
self-intersection, joint limits and physical realism remain unqualified after a
shape change. This adapter changes the exterior and skeleton; internal anatomical
shape, anatomically distinct organs, eyes and soft-tissue simulation require
their own geometry, provenance and validation. Receipts preserve these limits
alongside the source hash and deterministic validated-design hash.
