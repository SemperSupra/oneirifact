# Oneirifact R261 — MotionScore, multilingual movement ontology and qualification

## Status and scope

Oneirifact's authoritative source for the new grammar is [motion-language.js](../site/human/motion-language.js); its [browser review](../site/motion/index.html) and [negative-test suite](../tests/test_motion_score.mjs) are executable evidence.

**R261 candidate**: ten deterministic, typed SEMANTIC motion plans — partner dance, ballet, football throw, football catch, sword choreography, horseback riding, car driving, ledge jump, stair ascent and stair descent. A compiler expands timed phrases, sequence, parallel and repeat into actor/channel lanes and named event times. It verifies actor and prop identities, domains, timing, bounds and unblended conflicts. Nine style presets and EN/DE/TH controls exist.

**Held**: those ten plans are not yet new evaluated 3D clips. No sword, football, horse, car, stair or ledge geometry and no physical prop or body contact is constructed by the semantic compiler. No anatomical tissue force or deformable-organ physics is inferred from successful grammar checks. The R260 authored activities remain the current full-weight interactive 3D human review. Prior R245–R255 source models remain available only in the collapsed historical study archive as reproducible evidence, not the default public demonstration.

## Multilingual global concept sweep

| Tradition | First-party vocabulary or organizing idea | Oneirifact interpretation | Distinction |
| --- | --- | --- | --- |
| Laban, English | Body–Effort–Shape–Space; Weight, Time, Space, Flow | Expressive style axes, phrasing, spatial focus and tension | **Effort Weight** is not mass or measured applied force |
| Benesh | linked staves, beats, tempo and repeated phrases | Synchronization, musical beat grid, repeat and multi-actor tracks | Choreography alone is not force simulation |
| Eshkol–Wachman | limb segment orientations, planar/rotatory/conical motion | local rig frames and SO(3) movement trajectories | Geometric axes do not guarantee contact mechanics |
| German Bewegungsnotation | Schritt, Drehung, Gewichtsverlagerung, Geste | weight-transferring step vs independent gesture | A gesture can overlap locomotion |
| Thai นาฏยศัพท์, ภาษาท่า | ตั้งวง / วงบน / วงกลาง / วงล่าง; จีบ; ก้าวเท้า; ยกเท้า; กระดกเท้า | culturally named arm, finger, foot and head primitives | Preserve cultural meanings, original spelling, performer context |
| Spanish flamenco | compás, llamada, marcaje, remate, braceo, zapateado, desplante | musical rhythm, transition cue, gesture, heel strike, phrase ending | Heel impacts may create sound and ground reaction forces |
| Sanskrit/Bharatanatyam | adavu, korvai, hasta, tala, laya, nritya, abhinaya | repeated basic dance unit → composed phrase; hand plus eyes/face | Gestural meaning is not encoded by finger geometry alone |
| Sign languages | HamNoSys/SiGML manual and nonmanual features | fingers, palm direction, hand location, motion, brows, mouth, gaze | A sign cannot be inferred from handshape alone |
| Sports coaching | prepare, initiate, accelerate, contact/release, follow-through, recover | event-scoped tasks with equipment roles and measurable endpoints | Pose similarity is not technique or safety acceptance |
| Biomechanics | kinematics, muscle actuation, inverse/forward dynamics | execution and qualification of physical requirements | A semantic objective is not yet an anatomical force model |

References consulted in the global English, German, Thai, Spanish, Sanskrit/Indian and sign-language sweep. These are concept sources, not licenses to reproduce protected choreography or datasets:

- Laban and sport biomechanics: https://pmc.ncbi.nlm.nih.gov/articles/PMC11548666/
- Benesh resource hub: https://www.royalacademyofdance.org/benesh-international/benesh-resources/
- Actual RAD score archive: https://archives.royalacademyofdance.org/choreographic-scores
- Eshkol–Wachman coordinate geometry: https://pmc.ncbi.nlm.nih.gov/articles/PMC511073/
- Thai dance terminology: https://e-learning.srru.ac.th/course/info.php?id=225&lang=en
- Thai pair/single dances: https://www.silpathai.com/nat/r1.html
- Spanish flamenco practical vocabulary: https://enciclopedia.bgflamenco.com/es/diccionario/
- Bharatanatyam adavu modeling: https://www.tandfonline.com/doi/full/10.1080/08839514.2015.993557
- Hand gesture semantics in Sanskrit traditions: https://pustakalaya-org.github.io/vol09_sangita_natya/chapter14_hastas.html
- HamNoSys/SiGML manual/nonmanual motion data: https://pmc.ncbi.nlm.nih.gov/articles/PMC10744067/
- Biomechanical reference platform: https://opensim.stanford.edu/
- Browser timing/composition semantics: https://www.w3.org/TR/web-animations-1/

## Typed grammar

The stable AST, not a natural-language prompt, is the source of truth:

~~~text
MotionScore = {schema, id, title, actors[], props[], style, requirements[], score}
Score = Phrase(id, duration_s, Actions[], Events[])
      | Sequence(Score[])
      | Parallel(Score[])
      | Repeat(count, Score)
Action = {actor, channel, primitive, target?}
Event = {type, at_s, roles[]}
Style = neutral | slow | speedy | graceful | abrupt | robotic
      | clumsy | gentle | forceful
~~~

The program can be authored by a human graphical editor, a structured API or an agent, with identical validation. Channels: body, arms.L/R, hand.L/R, foot.L/R, face, eyes, breath, anatomy. Tokens use stable identity; EN/DE/TH are presentation languages. Registered non-English cultural lexemes are not silently rewritten as equivalent Western moves.

Example conceptually equivalent to the implemented football score:

~~~js
sequence(
  phrase('aim', 1.0, [
    action('thrower','hand.R','grasp','football'),
    action('thrower','eyes','fixate','target')
  ], [{type:'CONTACT_BEGIN', at_s:0.25, roles:['thrower','football']}]),
  phrase('windup',1.2,[
    action('thrower','arms.R','windup'),
    action('thrower','body','weight-shift')
  ])
)
~~~

The compiler produces sorted actor/channel intervals, explicit event timestamps, style axes, unresolved requirements and a deterministic JSON receipt. Invalid actors, props, channel/primitive combinations, nonfinite times, excessive loops, and simultaneous unblended writes to the same actor/channel fail closed.

Future operators NOT implemented: blend with mask/conflict policy, transition, branch, until, synchronize, mirror respecting chirality, contact-window, phase-shift, retime preserving beats/events, look-at, reach and object ownership handoff.

## Mathematics and data structures

- Define every trajectory in a named local frame (pelvis, palm, foot sole, prop, partner or environment). A rigid transform is in SE(3): a 3×3 proper rotation R and translation p in metres. The source human uses +Y up, seconds, radians and source rig inverse binds. Unit quaternion rotations must use hemisphere-aligned interpolation. A change in anatomy, footwear or morphology changes the binding and requires re-solving contacts.
- A phrase has normalized time u in [0,1], plus clock and named beat/event constraints. Cubic smoothstep (3u²−2u³) and quintic 10u³−15u⁴+6u⁵ are example easing/low-jerk candidates, not guaranteed physiological trajectories.
- The core numerical model requires q (joint positions), v (velocities), M(q,m) (morphology-derived mass matrix), Jc (contact Jacobian), τ (joint or muscle actuation), and λ (contact reaction forces). In a future dynamics solver: M(q,m)q̈ + C(q,v) + g(q,m) = τ + Jcᵀλ. A score's intended CONTACT_BEGIN event does **not** establish nonzero λ or collision-free motion.
- Validate nonpenetration, friction cones, changing support polygons, balance/COM, joint angle/velocity/torque and anatomical material constraints. Contacts must be continuously or adaptively evaluated around impact and release. A no-crossing sample does not prove grip, pressure or physical stability.
- Joint IK maps to the refitted 163-joint source skeleton; all full-weight skin influences remain conserved and exported. An organ reference should be attached to that same evaluated pose and morphology-specific frame. True organ deformation requires identities, constitutive tissue properties, local volume/pressure, material attachments, inertial response and independent acceptance; a rigid animation proxy is not equivalent.
- Proposed style vector z=(speed, expressive_weight, urgency, spatial_directness, flow_binding, precision), kept **separate** from physical mass, age, capability and force. A graceful actor may be massive; a forceful motif does not make the character physically stronger. The v0 compiler records presets and normalized progress. Style retiming/trajectory variation is not yet solved physically.
- A future trajectory optimizer may minimize weighted pose target error, contact error, balance error, jerk, muscle energy and perceptual style deviation. Each cost term requires dimensionless normalization, bounds and independent witnesses.

## Temporal state machine, hierarchy and lifecycle

~~~mermaid
flowchart TD
  A[Validate typed score] --> B[Bind identities, morphology and rig]
  B --> C[Bind environment and capability profile]
  C --> D[Plan phases, events and parallel channels]
  D --> E[Constrained IK and root motion]
  E --> F[Physical balance, prop and surface contacts]
  F --> G[Organ, muscle, tendon, skin and facial deformation]
  G --> H[Clothing, footwear and accessories]
  H --> I[Render, export, replay and review]
  E --> X{Unsupported or failed?}
  F --> X
  G --> X
  X -->|Yes| Y[Hold, record witness, retain original source]
  X -->|No| I
~~~

Interactive state lifecycle: UNBOUND → READY → PREPARE → APPROACH → CONTACT_PENDING → CONTACT_ACTIVE → RELEASE → RECOVER → COMPLETE; FAIL/ABORT branches are valid. Contact intent and *observed physical contact* are distinct state variables. Object handoff changes support ownership and must maintain friction/load constraints. Parallel actions need stable actor identity, exact synchronization policy and deterministic conflict resolution.

## Body/facial/manual/ocular primitive library

| Subsystem | Candidate primitive types | Physical implications |
| --- | --- | --- |
| Root & pelvis | hold, translate, step, turn, pivot, weight-shift, squat, plié, rise, sit, jump, land, lean, brace, recover | COM, foot support, inertial force |
| Arms | reach, swing, frame, port-de-bras, guard, windup, follow-through, parry, reins, steer | shoulder path, elbow clearance, external torque |
| Hands & digits | open, close, pinch, grasp, release, catch, point, touch, specialized equipment grips | individual phalanges, palm orientation, actual contact |
| Feet & toes | plant, lift, heel roll, relevé, tendu, point, flex, foot strike, stair tread | sole support, foot-ground friction, footwear |
| Face | neutral, smile, frown, jaw open, brow raise, blink, squint | expression units, eyelids, deformable facial tissues |
| Eyes | fixation, saccade, pursuit, gaze shift, convergence | iris, ocular rotation, eyelid coupling |
| Breath | inhale, exhale, pause, recover | ribcage/diaphragm/organ pressure not yet modeled |
| Anatomy | rig-follow, deformable tissue, volume conservation, organ contact and inertial response | requires organ material model; UNQUALIFIED |

## Required ten scenarios and acceptance

| Requested demo | Key object / event | Qualification still required |
| --- | --- | --- |
| Two partners dancing | both rigs, shared beat and handhold | paired step/turn, weight transfer, grip |
| Ballet dancer | stage, plié, relevé, turn, arabesque | toe support, balance, continuous pivot |
| Throwing football | weighted ball and release | hand grip, launch, ballistics |
| Catching football | incoming ball | gaze pursuit, contact and impact |
| Sword fight | two swords, opponents | hand grip, blade envelopes, parry and separation |
| Riding horseback | actual animated horse, tack and reins | seat/gait coupling and contact |
| Driving a car | cockpit, seat, wheel and pedals | posture, hands/pedals, occupant constraints |
| Jumping off a ledge | ledge and landing area | takeoff, flight, impact absorption |
| Stairs up | actual stair risers/treads | alternating plant, foot clearance and COM |
| Stairs down | risers/treads | controlled lowering and footfall support |

The candidate score library explicitly declares physical props/environment absent. None of these ten scenarios are marked kinematically or physically accepted. Follow-on 3D work must use the existing source rig and anatomy display, and provide actual visual/source geometry receipts rather than rendered pictures alone.

## Release and consumer contracts

Humans: a current-first demo, historical evidence hidden behind disclosure, keyboard accessible playback and score table, localized labels, wardrobe/anatomy filters, direct feedback including scenario and time. Automation: versioned JSON, typed schema validation, deterministic seek, immutable source IDs, negative controls and receipts. Agents: same typed API, explicit objective, preconditions, effects, ambiguity failures and no silent asset or source substitution.

Release gates: (1) grammar/score/negative/browser acceptance; (2) numerical full-weight 3D rig bake of new activities; (3) real actor/prop/environment contacts and source-preserving retarget; (4) facial/manual/ocular/organ deformation propagation; (5) experimentally grounded physical and perceptual validation. Do not promote semantic-only success to physical acceptance.
