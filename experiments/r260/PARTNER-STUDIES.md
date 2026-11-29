# Morphology-aware partner activity studies

`partner_activities.py` adds five finite, authored studies: an open-hand handshake
approach, a high-five approach, object handoff, shared carry, and a side step with
a facing partner. Each actor retains its original mesh, index topology, 163-bone
source rig, inverse binds and complete weights. These are editable kinematic
studies; they are not captured motion or a contact physics system.

The sampler requires both actors' actual measured source morphology. It uses
their shoulder and hip positions, arm and leg lengths, source palm offsets and
hand bases. Shared goals therefore respond to both actors, including the
1.55 m male / 1.85 m female diagnostic pair. Sex labels are not used to infer
arbitrary dimensions or to replace measured source geometry.

## Integration contract

```python
from technique_runtime import Actor
import partner_activities as partner

actors = [Actor(source_a, "actor-a", color_a, hand_sampler=partner.hands),
          Actor(source_b, "actor-b", color_b, hand_sampler=partner.hands)]
metas = [a.meta for a in actors]
frames = partner.sample_pair(metas, activity, time_s)
for actor, frame in zip(actors, frames):
    actor.stage(frame)
for actor, other in zip(actors, actors[::-1]):
    actor.arms(partner=other.anchors())
objects = partner.props(metas, activity, time_s)
```

`ACTIVITIES`, `PAIRED`, `GROUPS`, `DURATION`, `LABELS` and `NOTES` provide catalog
fields. Use `LABELS` for visible titles: all five are explicitly approach studies.
`hands` returns `(wrist_targets, palm_targets, contact_intents)` for the native
adapter. Frames retain the established R255 fields and add proper world
rest-delta `hand_R`, per-hand `5 × 3` finger angle arrays, world elbow poles,
explicit palm targets and source/contact metadata.

`props` returns zero or one visible box, with `id`, `shape`, `position_m`,
`rotation` (proper 3 × 3), `size_m`, RGBA `color`, `contact_phase` and `semantics`.
The exact same pose supplies the hand targets. The native producer must export
that geometry and its animation. Handoff has separate sender-only, shared and
receiver-only phases. Carry has explicit shared intent. Neither proves object
support, friction or grip.

## Corrections measured during local native preflight

The first complete source-skin preflight exposed unreachable goals. The handoff
path and height were corrected. For carry and dance, the original leg lengths
determine a finite pelvis lowering while authored plantar targets remain fixed;
source bones are never lengthened to reach them.

| Study | Original maximum IK target residual | Corrected residual in second preflight |
| --- | ---: | ---: |
| Object handoff | 49.94 mm | 0.0227 mm |
| Shared carry | 26.00 mm | 0.0306 mm |
| Side step | 15.77 mm | 0.0290 mm |

These are target residuals, not contact qualification. Across the five local
native exports, all original source attributes and inverse binds were bit
identical, the maximum full-skin native/GLB replay difference was below 1 µm,
and limb length drift was below 0.6 µm. Local Blender 4.3.2 is diagnostic only;
the public pinned producer independently qualifies final artifacts.

## Contact and realism remain held

The actual triangle audit exposed hand-to-torso and wrist/forearm crossings that
small target residuals did not reveal. The handoff was moved away from the torso,
open-hand contact intents now explicitly extend the fingers, and opposite-side
dance hands use opposing world normals. All original failure evidence is retained.

The current paired palm approach uses each original hand's full palmar envelope.
The source thumb is the extreme in that envelope. For the 1.55 m / 1.85 m pair,
this conservatively leaves approximately **71 mm between palm proxy points**.
That visible gap is a limitation: these approaches are not completed physical
handshakes, impacts or grips. A zero participant crossing count obtained with
this clearance is not a contact pass. Source hand shape, thumb articulation,
actual near-surface contact, wrist deformation and finger interlock still need
refinement.

Remaining arm/wrist self crossings, original source overlaps, coplanar/tolerance
cases and between-sample contact are reported without exemptions. The largest
examined shared-carry witness (female source, triangles 15454 and 15917) is an
upper-arm/axillary blend: its original weights include upper arm, spine, shoulder
and breast joints. Its 16.18 mm intersection segment is not a penetration-depth
measurement. A forearm orientation correction cannot be assumed to resolve it.

Rigid object intersections are not covered by the default body-only audit.
`contact_audit.py --include-rigid-props` adds actual animated GLB object triangles
to that audit. The first seven-sample box audit found **1,898 body/object
crossing triangle-pair observations during handoff and 2,069 during carry**.
These failures remain held even where participant/participant crossings were
zero. No hand target residual or authored ownership phase overrides them.

The subsequent object approach places the original open-hand envelope outside
the box face. Its receipts explicitly retain `object_surface_point_m` and the
**34–37 mm palm-proxy offset** from that face. This is a visibly incomplete
grip, not a hidden contact success. The shared box width now accommodates both
actors' outer hand targets, and the handoff box stays near the pair's center to
avoid pushing the dorsal hands back into either torso. The first corrected
shared-carry audit had zero body/object crossing pairs at seven sampled times,
while 2,204 self-crossing pair observations remained. The original box-crossing
evidence and intermediate regressions are retained for comparison.

## Focused validation

```sh
python tests/r260_partner_activities_test.py
```

The fixtures contain measured public-source morphology and original GLB hashes,
not replacement human meshes. Tests cover unequal and reversed actor order,
equal-source pairs, finite clips, proper rotations, complete finger arrays,
reachable original limb lengths, fixed stance targets, shared object identity,
ownership/release phases, opposite dance palm normals and immutable metadata.
Actual GLB surface audits and native replay remain required independently.
