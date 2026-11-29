# Evaluated contact inspection

The contact inspector reads the actual posed exterior vertices, with all of the
source skin influences, and records geometric intersection witnesses. It does
not correct motion or infer forces, stable support, friction, tissue mechanics,
or anatomical validity. Original animation, geometry, skin weights, source
bytes, pose overrides and the current playback time stay unchanged.

## Interface

```js
import {auditModelContacts} from '../human/contact-audit.js';

const report = auditModelContacts(model, {
  revision: sourceAndDesignRevision,
  floor_y_m: 0,
  max_witnesses: 64,
  isCurrent: () => sourceAndDesignRevision === currentRevision
});
```

This is a synchronous, bounded snapshot operation. Pause or capture the desired
frame before inspecting. A clip scanner must yield between frames, recheck its
revision before publishing a result, and preserve the original playback state.
`signal` and `isCurrent` reject already cancelled/stale work. They are not a
claim that JavaScript can receive new main-thread events during a synchronous
inspection. `createContactAuditSession(model).inspect(options)` is a convenience
runner, not a persistent physics or continuous collision service.

The default model selector admits the known 13,380-vertex exterior with its
163-joint skin. Separately attached anatomy, garments and rigid props are not
silently included. Other skinned surfaces require `mesh_indices: [index, ...]`.
The report identifies the exact selection and omitted mesh count. The lower
level `auditContactGeometry([{id, actor, positions, restPositions, indices}])`
supports explicit evaluated triangle meshes; `actor` groups separate surfaces
on the same participant. It accepts optional `vertexRegions` for source labels.

Set **`floor_y_m: null` for swimming or any scene without a known support
plane**. A water plane or a scene origin is not automatically a solid floor.
The minimum world Y coordinate remains observable, but floor clearance and
penetration are null and the floor result is `NOT_EVALUATED_NO_SUPPORT_PLANE`.

## What is measured

| Result | Meaning |
|---|---|
| `strict_self_crossings` | Nonadjacent triangle-pair intersections within one participant's supplied surfaces. |
| `strict_between_crossings` | Triangle-pair intersections between supplied participants. |
| `coplanar_overlaps_unresolved` | Overlapping nearly coplanar triangles; no volume penetration conclusion. |
| `interior_samples` | Bounded source vertices consistently inside an eligible closed target in three ray directions. |
| `minimum_floor_clearance_m` | Exact minimum of the supplied evaluated vertices above the explicit horizontal plane; null without one. |
| `actor_support` | Weighted hand/foot minimum heights and evaluated source hand-patch orientation. |
| `coverage` | Supplied triangles, tested candidates, budget exhaustion and frame-only scope. |

Counts are **triangle pairs**, not distinct collisions, affected organs, or
penetration depth. Every retained crossing has the original triangle IDs,
vertex IDs, a point on the intersection segment, its length and source region
labels. Region labels use the strongest existing skin influence; they are not
new anatomical segmentation or a clinical landmark.

## Geometric method and bounds

The inspector copies the evaluated coordinates, builds a bounding-volume
hierarchy and checks overlapping triangle boxes. A box overlap is only a
candidate. A strict crossing requires both triangles to straddle the other's
plane beyond tolerance and their line sections to overlap by more than the
tolerance. Default tolerance is **0.0001 m**, or **0.1 mm**. Tangency and
boundary-only touch do not become strict penetration. Overlaps smaller than
tolerance remain outside this gate.

Self pairs sharing a vertex or an **exact source-coordinate seam** are
excluded. No approximate weld is introduced. This exclusion avoids calling
ordinary adjoining surface triangles collisions, but also means adjacent
triangle folds and seam separation need separate topology/deformation checks.
Separate mesh pairs on the same actor are inspected without a shared-index
exemption.

Containment is deliberately narrower. It requires one connected closed target,
consistent winding, no degenerate or nonmanifold triangles, and a complete
self-inspection with no crossings or unresolved coplanar overlaps. Three ray
directions must agree, duplicate edge hits are merged by the declared tolerance,
and points within tolerance of the surface are ambiguous. Other target solids
report `NOT_RUN_TARGET_SOLID_UNQUALIFIED`. The admitted human exterior is not
silently treated as a certified solid.

Defaults allow 240,000 supplied vertices, 160,000 supplied triangles, one million candidate tests and 64
retained witnesses per pair. A witness limit truncates the detailed examples,
not the crossing count. A candidate limit marks unfinished coverage; an empty
partial result is never a clearance pass. Degenerate triangles are reported
and excluded from intersection arithmetic. Nonfinite coordinates, invalid
indices, unsupported selection and oversized inputs fail before inspection. Coordinate magnitudes above one million metres are rejected before arithmetic.

## Hand and foot evidence

Hand and foot subsets come from source weights, not target positions. The
hand-patch normal comes from the actual evaluated triangles around a rest-frame
anchor selected between the wrist and finger bases. The palmar side uses the
source's anatomical handedness: the cross product of wrist-to-middle direction
and little-to-index direction is positive on the left hand and negative on the
right hand. This convention stays stable when the source hand rotates; a sign
chosen from world +Z does not.

The source curvature provides a separate side witness: proximal-to-distal
directions of all five naturally curled source fingers project positively onto
this normal for both hands in both male185 and female155 fixtures. The measured
projections are about 45.12/21.00/27.02/22.51/18.78 mm for the male source and
34.72/16.07/21.02/17.51/14.52 mm for the female source. These original bone
coordinates, the handedness rule and the evaluated skin triangles provide
separate checks. They do not infer grip strength or a physiological joint limit.

For example, the original push-up at 1 s has actual palmar skin normals with
**Y = +0.891640 on the left and +0.891635 on the right**, meaning they face up.
The left witness is source vertex 10313 and triangles 19616/19617/19619/19622/
20294; the right is vertex 3645 and triangles 6378/6379/6380/6385/7059. These
evaluated surface measurements independently corroborate the activity
controller's wrist-frame finding. They also reveal why a target-position check
could pass with the wrong hand orientation.

An earlier inspector forced the rest normal toward +Z and therefore selected
the **dorsal** patches. Its apparent downward dot product of 0.827 is retained
as a failed oracle result, with a regression requiring the original palm-up
pose to be detected. Source-patch identity and visual inspection remain part of
review; the hand surface, fingers, wrist, intended support mode and contact
height must be considered together. Fingertip and fist support require their
own contact intents. A palm-normal result does not certify those variants or
load-bearing support.

## Reproduction and baseline defects

```sh
node tests/test_contact_audit.mjs site/motion/data
node tests/audit_motion_contacts.mjs site/motion/data contact-baseline.json
```

The first command exercises 18 adversarial cases: separated, overlapping-box-but-clear,
crossing, touching, fully contained, open, self-crossing, seam, floor,
no-floor, degenerate, malformed, budget and cancellation cases. With the real
assets it also checks source and pose immutability and the selected hand patch.

The second scans **37 source frames** across the existing push-up, wrestling,
judo, male/female front crawl, cartwheel and standing products, including the
recorded wrestling transition at 2.208333 and 2.25 s. Source GLBs are resolved
through their versioned catalogs and verified by byte count and SHA-256. It is
an evidence producer that preserves failed source clips; it does not return a
fictional collision acceptance.

Observed baseline examples on the unchanged R259 public source:

| Source activity/frame | Strict self pairs | Strict participant pairs |
|---|---:|---:|
| Push-up, 1 s | 120 | 0 |
| Wrestling, 2.208333 s | 1,756 | 2,482 |
| Wrestling, 2.25 s | 319 | 750 |
| Judo, 2.5 s | 937 | 2,262 |
| Male front crawl, 3 s | 233 | 0 |

These values expose a substantial remaining geometry/contact problem even when
the original target-distance and floor checks passed. They do not establish
that every intersection is a newly introduced motion defect: source folds,
rest posture, facial details and toe geometry can already intersect. Compare
the exact source baseline and proposed motion at matched frames and morphology.
Sparse frame inspection cannot clear the motion between those frames.

An initial scan incorrectly assigned the water reference plane as a floor.
That harness result is retained separately as negative evidence; the corrected
scanner explicitly disables floor evaluation for swimming. Its surface
intersection measurements were unaffected by the support-plane correction.

An independent SciPy/HiGHS convex-feasibility check confirmed 80 retained actual
triangle witnesses from push-up, wrestling and crawl, with positive barycentric
weights on both triangles. All 80 translated negative pairs were rejected.
Maximum equality residual was 2.23e-16 m. This cross-check covers those retained
witnesses only, not every counted pair or the intervals between sampled frames.
The exact input triangles, independent validator and receipt accompany the
baseline evidence.

## Recorded native source review

Motion Studio also exposes a separate **Recorded source contact review**. The complete existing collection has 30 studies and 153 source clips, sampled at nine times per clip (1,377 poses). These reports use the unchanged exported geometry, all source influences and rigid context in local Blender 4.3.2, followed by an independent complete-vertex GLB replay check for each study. The compact index records each source GLB and full audit digest. Its 1 micrometre strict-crossing tolerance is distinct from the live inspector's default 0.1 millimetre tolerance. Counts from these two methods are not interchangeable.

The table retains total self crossings, self triangle pairs absent from the exact rest baseline, crossings between actors and crossings with supplied rigid objects. Selecting a recorded time seeks that source clip. Revised morphology or detail poses carry an explicit source-only scope; generated activities hide the recorded table and use the live inspector. New native display packs supply their own hash-verified surface report, including their exact producer runtime.

The sweep retains every failure. All 153 source clips contain at least one sampled self crossing, including defects already present at rest. The existing wrestling and judo studies also have interparticipant crossings. Neither a source-rest subtraction nor a zero sampled interparticipant count is a physical-contact or continuous-separation acceptance. Coplanar overlap, containment, contact depth, garments, internal anatomy and continuous collision remain outside this recorded strict-crossing sweep.

Reproduce with `experiments/r260/sweep_catalog.py` using the exact restored catalogs and its documented Blender invocation. The original full reports remain separate from the small browser index.
