# Activity studies: support, swimming and partners

The Activity Lab creates 13 original clips on the current source rig: three
push-up support variants, five swimming strokes and five paired interactions.
These are **authored kinematic studies**. They are useful editable stress inputs
for the contact diagnostics, not accepted sports technique or simulated bodies.
The original source clips remain available and unchanged.

## Available studies

| Group | Studies | Distinct behavior |
| --- | --- | --- |
| Support | Palms down, fists, fingertips | Separate wrist orientation, digit configuration and actual hand-skin floor fitting; toe phalanges stay extended against the floor while heels rise. |
| Swimming | Front crawl, backstroke, breaststroke, butterfly, sidestroke | Separate arm paths, elbow poles, forearm roll, wrist orientation, recovery, breathing cue and kick phase. |
| Partners | Handshake, high five, counterbalance squat, mirrored arms, corridor translation | Independent actors, measured limb lengths, explicit meet/release or clearance intent and reproducible shared timing. Lateral and corridor translation paths test proximity; they do not model walking footfalls. |

The flat-hand push-up now defines the palmar normal as downward and the fingers
as forward. Its source thumb and finger segments are flattened in the support
plane. Fists use inward-facing palms and closed digits; fingertip support is a
separate raised-palm configuration. The contact adjustment evaluates the actual
weighted source hand vertices. It does not treat a correctly placed wrist as
proof of correct hand posture or force-bearing support.

The arm and forearm orientations follow the solved elbow plane before the final
wrist-frame solve.
Backstroke and butterfly recovery use 99% of measured arm length, so the
recovery actually extends the source arm. Swimming hand orientation stays near
the source forearm frame and blends a small phase-dependent orientation cue;
this avoids a reproduced wrist flip from unconstrained direction interpolation.
Breaststroke kick preparation abducts the legs outward and turns the feet
outward. Its forward hand recovery passes below the face and fits each weighted
hand to its own side of the midline.
Each activity uses current inverse binds, actual bone lengths, all 163 source
joints and all original weights. Swimming trajectories are expressed around the
current shoulders and measured arm reach. They are rebuilt after a body refit.
Age and sex labels do not infer ability, strength or medical suitability.

## Reuse and export

```js
import {
  ACTIVITY_CATALOG, appendActivityClip, sampleActivityIntent
} from './human/activity-motion.js';

const {animation, receipt} = appendActivityClip(model, 'swim-front-crawl');
model.pose(animation.name, 1.25);
const intent = sampleActivityIntent(model, 'swim-front-crawl', 1.25);
// serializeMotionGLB(model) exports the generated tracks with the original clips.
```

`compileActivityClip` returns an ordinary animation without installing it.
`appendActivityClip` installs or replaces only its `r260:<id>` clip. Options are
`actorIndices`, `duration` (2–12 seconds), and `fps` (12–60), with a 720-interval
maximum. Two-person studies require two independent bound source actors.
`activityHandFrames` provides evaluated source palm normals and anchor positions
for independent review. Source bytes, bind geometry, topology and skin weights
remain unchanged. Detail overrides are separate; an explicit user finger/wrist
layer can invalidate activity contact and must be reported as such.

Partner hand meets use the actual full-weight hand surface against a shared
plane, with a small morphology-scaled clearance. The entry and exit orientations
blend from the resting hand frame. This is a narrowly scoped geometric guard,
not a grip, a solid-body collision solver or a whole-body clearance guarantee.

Generated tracks use linear translations and hemisphere-aligned quaternion
interpolation. Seek, replay, loop and GLB export use the existing motion runtime.
The receipt includes the source identities, reachable-target residuals,
adjacent root/quaternion changes and declared contact intent. The target
residual is not an independent surface-contact measurement.

## Reference basis and limits

The swimming paths are original qualitative interpretations of primary teaching
references. No motion-capture dataset or source trajectories were copied:

- [U.S. Masters Swimming: freestyle](https://www.usms.org/fitness-and-training/articles-and-videos/articles/how-to-swim-freestyle): forward reach, catch, bent-arm pull, recovery and roll/breath timing.
- [U.S. Masters Swimming: backstroke](https://www.usms.org/fitness-and-training/articles-and-videos/articles/how-to-swim-backstroke): straight overhead recovery, entry near shoulder width and an underwater bent-arm pull.
- [U.S. Masters Swimming: breaststroke pull](https://www.usms.org/fitness-and-training/guides/breaststroke/pull): outward setup, inward closure and forward recovery rather than pulling to the hips.
- [U.S. Masters Swimming: butterfly](https://www.usms.org/fitness-and-training/articles-and-videos/articles/how-to-swim-butterfly): simultaneous pull/recovery and separate kicks near entry and exit.
- [U.S. Navy swimming and water-survival instructor manual, Chapter 8](https://www.netc.navy.mil/Portals/46/NETC/manual/P1552-16.pdf?ver=RzDF03PvBn4gFo7_2E9E6Q%3D%3D): asymmetric sidestroke arms, scissors kick and glide.

There is no fluid, buoyancy, muscle, force, grip or contact-response solver here.
The water elevation is a reference surface. Soft-tissue penetration, joint
limits, palm pressure, digit load, breathing clearance and whole-body technique
remain separate qualification work. Kinematic fit can still stretch or fold
the skin around source joints. Body-only triangle inspection has reproduced
remaining elbow, wrist and digit folds, including closed-fist folds after thumb
opposition was improved. These remain explicit failures requiring source-skin
or corrective-deformation work. Clothing, footwear, anatomy and props are
separate surfaces and require separate inspection. The paired targets remain
useful contact and clearance stress inputs.

## Reproducible qualification

Run `node tests/test_activity_motion.mjs site/motion/data receipt.json` after
restoring the pinned public motion and morphology assets. It exercises actual
male/female source rigs and the paired full-weight source. It verifies unit
quaternions, finite geometry, source preservation, exact loop/seek behavior,
downward palm orientation, sampled full-skin floor clearance, participant
identity, bounded input rejection and generated-animation GLB replay. Follow-up
regressions measure actual elbow/wrist support direction, palmar finger folding,
side-phased straight-arm recovery, outward foot separation, and weighted hand
clearance from the shared contact or recovery plane.
The resulting receipt declares this bounded envelope and retains wider physical
and collision acceptance as unqualified.
