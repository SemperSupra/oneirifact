# Actual exterior surface crossing review

`contact_audit.py` measures the animated original exterior triangles in an actual
GLB. It independently decodes and replays the original hierarchy, inverse binds,
quaternion interpolation and all three influence sets (12 packed slots, up to
nine nonzero influences). It does not substitute skeleton targets or collision
capsules for the rendered skin.

Blender's BVH supplies candidate triangle pairs. A separate NumPy narrow phase
uses signed distances to both triangle planes, their line of intersection and
overlap of the two line intervals. A confirmed transverse crossing requires
strict straddling of both planes and positive intersection length outside the
declared numerical band. The geometric construction follows [Möller's original
1997 triangle intersection paper](https://fileadmin.cs.lth.se/cs/Personal/Tomas_Akenine-Moller/code/tritri_tam.pdf).
No reference implementation was copied.

The default numerical band is **1 µm**. It is a classification tolerance, not an
anatomical clearance or allowable penetration. Reports retain every confirmed
triangle pair and detailed witnesses for the largest intersections: original
triangle and vertex IDs, actual world triangles, intersection endpoints,
intersection length, plane distances and barycentric coordinates.

## Self adjacency and source defects

The admitted source contract is one indexed exterior primitive per actor skin.
Unsupported multi-primitive actor skins fail explicitly. Same-face and shared
source-edge pairs are excluded from the nonlocal crossing count. Exact source
coordinate duplication is considered adjacency only when the complete original
skin influence field also matches. No epsilon welding or source edits occur.
Pairs sharing only one source vertex remain tested because an interior crossing
can occur away from that vertex.

Each actor is also audited at its original source node transforms, without an
animation. Every animated self-crossing pair is then classified as present or
absent in that source-rest sample. Existing source defects remain in the total;
they are not excused. Source-rest actors can occupy the same origin, so no
inter-participant claim is made from their unanimated overlap.

## Reproduced R255 findings

The following are actual sampled GLB surface findings from the preserved R255
packages. They count intersecting triangle pairs, not independent anatomical
lesions or penetration depth.

| Clip and time | Actor A self | Actor B self | Between participants | Self pairs absent at source rest |
| --- | ---: | ---: | ---: | ---: |
| Wrestling, 0 s | 8 | 17 | 264 | 0 |
| Wrestling, 1.5 s | 1,343 | 496 | 2,125 | 1,814 |
| Judo study, 2.25 s | 359 | 485 | 2,387 | 818 |
| Push-up, 0 s | 167 | — | — | 150 |
| Sit-up, 2 s | 1,339 | — | — | 1,321 |

The original self baselines contain 8 male and 18 female crossing pairs under
this test. The local diagnostic uses Blender 4.3.2; production qualification is
separate and uses the pinned public producer. The NumPy replay at wrestling
1.5 s was checked against the independent JavaScript GLB evaluator over all
26,760 source vertices, with maximum disagreement below `8e-16 m`.

## Running the bounded diagnostic

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python experiments/r260/contact_audit.py -- \
  --model path/to/motion.glb --output path/to/surface-crossing.json \
  --times 0 0.75 1.5 2.25 3 4 5 --dump-replay path/to/replay-probe

python tests/r260_contact_audit_test.py

node tests/r260_contact_replay_independent.mjs \
  path/to/motion.glb path/to/replay-probe path/to/independent-replay.json
```

For handoff/carry or other visible rigid props, add `--include-rigid-props`.
The audit then replays the actual unskinned GLB mesh through its animated node
hierarchy and runs the same independent narrow phase for each body/object pair.
Reports distinguish `SELF`, `INTER_PARTICIPANT` and `BODY_OBJECT` and include a
separate `body_object_crossing_pairs` total. Body/object crossings receive no
intentional-contact exemption. Object/object and rigid self intersections remain
outside this option. The all-vertex independent replay probe also includes every
rigid prop when the option is enabled.

Two additional BVH controls run inside Blender and verify an actual body/object
crossing, the same object moved clear, and distinct participant classification:

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python tests/r260_contact_audit_test.py
```

The focused falsification controls include AABB-overlapping but disjoint
triangles, a known one-metre intersection, changed geometry with identical
triangle identity, winding and rigid-coordinate invariance, shared-vertex
crossings, edge/point contacts, coplanar overlap, submillimetre crossings, exact
source equivalence, invalid inputs and degenerate triangles.

## Limits that remain held

- Coplanar overlap and geometry within the numerical band are distinct unresolved
  categories. They are not silently accepted as separation.
- Shared-edge fold-over and local inverted or degenerate faces require a
  separate local deformation/topology review.
- A completely contained surface can escape a surface-crossing-only test.
  Closed-volume containment is not qualified.
- Sampled times do not prove continuous-time separation between samples.
- Intentional contact never exempts a confirmed transverse crossing.
- The report does not establish tissue compression, penetration depth, forces,
  friction, stable grip, support, balance or biologically realistic deformation.
- Rigid props are excluded by default and require `--include-rigid-props`.
  Anatomy overlays, cloth and internal organs remain outside the diagnostic.

Zero transverse crossings at a sample therefore means exactly that bounded
observation. It is not a contact, physics or realism pass.
