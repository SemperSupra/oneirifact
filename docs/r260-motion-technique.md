# R260 motion technique and source-rig contract

## Corrected source behavior

The published R255 `push_up` GLB has upward-facing palmar normals throughout the
four-second clip. An independent read of its saved animation at 49 times found
the dot product of each anatomical palmar normal with world down to be −1 within
3 × 10⁻¹¹. The original producer inferred a hand-plane normal and forced its
global Z component positive. On the admitted `female185flat` hand geometry,
that selects the dorsal side. It also leaves rotation about that normal free.

The correction uses the named wrist, middle MCP, index MCP and little MCP,
including left/right chirality. It explicitly maps both the palmar normal and
the direction of the fingers. Standard push-ups now use palms down and fingers
toward the head. Fist and fingertip support are separate named activities.
Their contact receipts retain their actual source regions rather than calling
them standard palm support. Toes are articulated at the existing source joints.

The admitted rest fingers are partly curled, so zero joint amounts are not
equivalent to flat fingers. The adapter first measures source-rest digit
extension. Small source-joint rotations then bring the thinner distal pads to
the actual palm support plane for the standard variant. The fingertip variant
keeps its palm raised and fits each of five existing distal source patches to a
shared plane. The fist variant explicitly flexes the MCP joints and adducts the
source thumb; actual knuckle and fingertip heights remain separately observable.
These static pose fits do not deform the bind mesh or simulate tissue pressure.

The published R246 crawl is also an actual motion defect, independent of its
targets. Across 49 saved-GLB samples, the wrist moves laterally by only
1.2–2.2 mm relative to its shoulder, and elbow flexion remains approximately
72–158° in the male source and 73–155° in the female source. The original
recovery image shows the resulting cramped arm path. R260 supplies separately
authored entry, catch, pull, push and recovery phases with measured source arm
lengths. Backstroke, breaststroke and butterfly add distinct body orientation,
arm timing, kick timing and recovery paths.

These are kinematic studies informed by coaching descriptions. Neither target
agreement nor this technique review establishes physical load bearing, fluid
propulsion, safe exercise, complete physiological limits or coaching acceptance.

## Primary references and interpretation

| Reference | Information used | Authored implementation choice |
| --- | --- | --- |
| [ACE: Push-up](https://www.acefitness.org/resources/everyone/exercise-library/41/push-up/) | Flat palms, fingers forward, straight torso and dorsiflexed ankles | Source hand basis, independent hand/foot support targets, straight trunk and explicit toe extension |
| [Swim England: Front crawl](https://www.swimming.org/masters/improving-front-crawl-technique/20/) | Forward entry, complete underwater arm action, recovery with shoulder rotation | A bounded three-dimensional wrist path, bent recovery elbow and a six-beat study cycle |
| [Swim England: Backstroke arms](https://www.swimming.org/members/backstroke-arm-technique/) | Alternating arms, straight aerial recovery, outward palm entry and bent underwater pull | Supine body, half-cycle arm separation and separate recovery/pull shapes |
| [Swim England: Breaststroke](https://www.swimming.org/masters/improving-your-breaststroke-technique/15/) | Out-sweep/in-sweep, forward recovery, heels toward the seat, turned-out feet and coordinated kick | Simultaneous source-scaled hand path, morphology-dependent centreline reach and explicit glide |
| [Swim England: Butterfly](https://www.swimming.org/masters/advanced-butterfly-stroke-technique/) | Simultaneous pull and aerial recovery, close legs and two kicks per arm cycle | Symmetric arm sweep, bounded torso undulation and two dolphin-kick phases |

The numerical angles, periods, path coordinates and root displacement are
declared authoring decisions. They are not measurements copied from athletes.
Swimming is shown against a static water-level context; no fluid force is solved.

## Producer API

`experiments/r260/motion_technique.py` is pure NumPy. It exports `ACTIVITIES`,
`GROUPS`, `PERIOD`, `DURATION`, `NOTES`, `SOURCES`, `sample(...)`, `hands(...)`,
`hand_frame(...)` and `hand_rotation(...)`.

```python
frame = sample(actor.meta, activity, time_s, actor_index=0)
actor.stage(frame)
observed = actor.arms(partner=None, record=True)
```

The new `experiments/r260/technique_runtime.py` exports an `Actor` subclass:

```python
actor = Actor(source_case_directory, identity, rgb, hand_sampler=None)
```

The optional sampler has the existing signature
`hands(meta, frame, shoulders, chest=None, partner=None)` and returns
`(wrist_targets, palm_targets, contact_intents)`. `shoulders` contains the actual
current source shoulder positions after posing the body. A palm target must
have an explicit `hand_R`; the adapter subtracts the measured original palm
offset to resolve the wrist. Non-ground palm intents, including object and
partner contact, are measured at the exact palm source vertex. Ground intents
are measured using their explicit source region.

### Frame fields

All positions use metres in canonical coordinates: +Y up and +Z anterior in
the original standing source. Time uses seconds; angles use radians.

| Field | Meaning |
| --- | --- |
| `R`, `foot_R[side]`, `hand_R[side]` | Proper 3×3 rotations mapping original source-rest vectors into world vectors; they are not local joint quaternions |
| `hip`, `feet[side]`, `wrist_targets_m[side]` | Explicit world joint targets |
| `elbow_poles_m[side]`, `knee_poles_m[side]` | Optional world pole positions |
| `wrist_offsets_body_m[side]` | Aquatic wrist offsets resolved from the actual shoulder through `R` |
| `elbow_pole_offsets_body_m[side]` | Pole offsets resolved from the actual shoulder through `R` |
| `finger_angles_rad[side]` | 5×3 joint amounts, positive toward the anatomical palm using each source digit's rest-derived axis |
| `finger_spread_rad[side]` | Optional five base-joint amounts about the source palmar axes; the fist study uses the measured thumb-to-finger direction for thumb adduction |
| `toe_angles_rad[side]` | Three segment amounts, or a 5×3 matrix; positive plantar flexion; the big toe retains its two source segments |
| `hand_forward_from_forearm[side]` | Optional recovery-phase alignment of the hand's finger direction with the actual solved forearm |
| `head_R` | Optional explicit world rest-delta head orientation; its current source joint position is preserved |
| `contacts` | Authored intent; copied into observations and augmented with actual source-geometry measurements |
| `technique` | Version, support variant or stroke phase/timing, water plane and explicit mechanics status |

An imposed wrist frame can disagree with the arm solver's otherwise arbitrary
forearm roll. The adapter minimally swings the desired anatomical hand frame
onto the actual solved elbow–wrist axis, then poses both existing lower-arm
subdivision bones with the same rigid delta. This preserves joint endpoints,
segment lengths and source subdivision relations while avoiding an accidental
roll discontinuity at the wrist. It does not model radius/ulna contact mechanics
or establish a reduction in self-intersections. Independent partner surface
audits retained crossing diagnostics after this change; the largest examined
witness was an axillary/upper-arm source blend fold, not a wrist contact.

### Source-derived metadata and observations

The adapter adds actual shoulder/elbow/wrist positions, arm and leg lengths,
and each hand's source basis, palm offset and source vertex ID. The optional
`palmar_surface_extent_m` and `palmar_surface_interval_m` describe the original
source-rest hand envelope relative to that palm anchor. They are not posed
tissue-clearance estimates.

`meta.technique_support[activity][side]` stores wrist and ankle heights calibrated
from the complete evaluated source hand/foot with the intended digit pose.
It includes the selected source contact vertex and its offset. No proxy hand,
capsule human, weight reduction, bind edit or mesh replacement is introduced.
`finger_flat_angles_rad`, `palm_support_angles_rad` and
`fingertip_support_angles_rad` retain the measured amounts per source morphology.
`fingertip_support_fit` records the bounded search and resulting spread of the
five distal source patches. Palmar region selection requires majority wrist
weight, so a thumb tip cannot be counted as a raised palm touching the floor.

Each observed row reports actual hand basis, elbow flexion, wrist/elbow/shoulder
positions, whole-hand minimum height, per-region source counts and clearances,
contact residuals, whole-skin minimum height and source limb-length drift.
The full original exporter and bake path are reused, including all three
JOINTS/WEIGHTS sets and up to nine positive influences per vertex.

## Qualification commands

```sh
python tests/diagnose_r260_published_technique.py site /evidence/published-diagnosis.json
python tests/r260_motion_technique_test.py /exact/source-inputs
blender --background --python tests/native_r260_motion_technique.py -- /exact/source-inputs /evidence/native --case=female185flat --export
blender --background --python tests/render_r260_motion_technique.py -- /exact/source-inputs /evidence/images
```

The pure tests use all three admitted source rigs and include wrong-side and
wrong-roll negative controls. They check finite rotations, source immutability,
fixed support targets, distinct variants, source-scaled stroke paths and invalid
input rejection. The native witness measures all 13,380 actual source vertices,
checks full-weight CPU skinning against Blender, evaluates 16 cycle phases and
exports without modifying original attributes or inverse binds. Native images
provide separate visual evidence; source targets alone do not qualify a motion.
Native negative gates additionally require the standard palm orientation,
forward fingers, all five fingertip patches near the support plane, the raised
palm in the fingertip variant and the actual knuckle patch in the fist variant.

Local Blender 4.3.2 results are explicitly `LOCAL_PREFLIGHT_ONLY`. Canonical
production remains the separately pinned Blender 5.2.4 workflow. Self/partner
surface crossings, support patch completeness, motion interpolation and
technique realism require their separate evidence; a low wrist residual does
not establish any of them.
