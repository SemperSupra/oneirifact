# Human model demos

The browser has three connected human-model views: **Anatomy**, **Body shape**,
and **Motion**. Home returns to the wider project showcase. Each view uses the
same `site/human/human.js` navigation, current-page indication, theme preference,
keyboard focus treatment and mobile navigation. The route and appearance
contract is available at `human/navigation.json`.

## Anatomical visibility and coordinates

Changing a system is a visibility decision. It must not scale, translate or
recenter the organ geometry. `gallery/anatomy_frames.py` reads every position in
each unchanged admitted display GLB, evaluates its original node transforms,
and derives camera metadata. It verifies the model SHA-256 and byte length
against the restored source catalog before using it.

The male and female atlas systems use their corresponding whole-donor frame.
The sixteen R232 mammary components retain the explicitly identified same HRA
female v1.10 source frame. The recovered pineal subsets retain their explicitly
pinned male/female donor coordinates, including the higher-resolution female
subset. The separate pregnancy reference, historical pelvis, CT candidate and
grouped CT digits keep separate reference frames. The UI explicitly says when a registered full-body frame is
unavailable; a sex label or bounding-box overlap is not a registration.

The frame metadata is written to `site/anatomy/frames.json`. Canonical system
views are derived beside the unchanged, hash-verified reference assets. The
camera has numeric target, radius,
field of view and zoom limits. This also avoids model-viewer's default maximum
distance clamping a full-body camera down to a small organ. Switching systems
preserves manual orbit, pan and zoom. Front, Side and Reset view explicitly
restore the full reference frame. A still preview remains a whole-reference
image rather than pretending to show the selected system.

## Reproducible source overlay

`gallery/restore_anatomy_release.py` verifies/restores the exact reference pack
and then builds canonical membership views and separate frame metadata. `gallery/restore_adult_design_release.py`
verifies/restores the exact R237 morphology pack and then applies
`gallery/human_shell.py` to its delivered HTML. The overlay adds navigation,
theme styling and a consistent page title. `morph/human-shell-receipt.json`
records original and delivered HTML hashes. Geometry, evaluator code, rig,
saved-design format and source licenses are unchanged.

The morphology view generates exterior geometry with adult age-design,
stature, muscularity, mass-shape, torso dimensions, spine flexion and eleven
regional controls. The shared saved design can be transferred into Motion
Studio, where each selected actor's exterior, all 163 joint heads and inverse
binds are refitted. Original motion rotations and timing are reused, and
paired actors can have different designs. See `docs/parametric-human.md` for
the numerical contract, scene-anchor policy, complete influence preservation,
derived GLB export and contact/prop limitations.

Anatomical reference configuration remains independent of gender and
presentation. A custom design marked `UNSPECIFIED` does not inherit anatomy
from its appearance or the previous actor. Rebinding uses each applied
design's hash and the revised rest skeleton. Available male/female source
structures remain partial; this is not a complete sex-specific organ generator.

Source-supported detail controls expose hand presets, individual finger curls,
toe curl and jaw opening as explicit local pose masks. Clearing them restores
the authored channel. Exact iris IDs support independent left/right colors;
optional ocular shell transparency permits inspection. Source eye component
coverage is reported. R259 adds source-based blink and brow controls, bounded facial expression compositions and per-eye geometry-centered gaze. See [facial and ocular controls](facial-and-ocular-controls.md) for source pins, masks, the inherited brow cross-weights and remaining orbital/contact limits. Optics and soft-tissue mechanics remain unmodeled. The explicit **Inspect face** action frames the current face and reference eyes, then follows the chosen head; filters themselves never reframe.

## Shared anatomical systems and motion

`site/human/anatomy-taxonomy.json` binds exact source IDs and names to primary
and explicit secondary systems. `gallery/refine_anatomy_catalog.py` builds
static views without changing source coordinate accessors, ordered triangle
indices, transforms or materials. The original catalog and assets remain
unchanged. A shared structure can appear in more than one static system view;
the unique inventory never counts it twice. The browser inventory explains
partial surfaces, anatomical lines and missing components.

`site/motion/anatomy-motion.js` loads and verifies the original reference
assets, applies the same taxonomy, and derives a separate kinematic binding
to each actor's complete rest rig. Source mesh positions, all source skin
influences and original animation bytes remain unchanged. The field that
maps a source position is independent of its system label. Changing filters
changes draw selection only. Primary/secondary membership uses OR selection
and a structure is drawn once when several of its systems are selected.

The motion view exposes `window.motionStudio.loadAnatomy()`,
`setAnatomySystem(id, visible)` and `setExteriorMode('solid'|'ghost'|'hidden')`.
Anatomy is optional and loads on request. Paired actors use separate source
skin namespaces. Anatomy binding receipts explicitly retain approximate
registration and missing tissue mechanics; successful transport does not
establish anatomical realism. The camera and playback clock do not reset
when visibility changes or anatomy finishes loading.

## Qualification

`python3 -m unittest discover -s tests -p 'test_anatomy_frames.py' -v` checks
analytic affine bounds from actual coordinates, false accessor metadata,
nonfinite data, graph cycles/multiple parents, source hash drift, small-organ
frame association, independent reference isolation and overlay custody.

After restoring the packs and exact model-viewer dependency, run
`node tests/smoke_anatomy.mjs` and `node tests/smoke_adult_design.mjs site`.
`ONEIRIFACT_CHROMIUM` optionally names an explicit executable; otherwise the
existing standard Chrome/Chromium locations are used. These actual-browser
checks inspect camera getters after load, retain full-body framing across
small-organ swaps, deliberately reintroduce per-organ auto-fit as a negative
control, check reset recovery, verify shared navigation/theme behavior and
exercise desktop, tablet, mobile and landscape layouts. Set `RUNNER_TEMP` to a
witness directory to retain screenshots and `anatomy-frame-*.json` receipts.

These checks establish visibility/camera and shell behavior. They do not admit
anatomical registration, completeness, soft-tissue mechanics or physical-device
and native assistive-technology behavior.

The pinned model-viewer dependency initializes its embedded Meshopt WebAssembly
decoder. Anatomy, Body Shape and model inspector pages therefore permit
`script-src 'self' 'wasm-unsafe-eval'`; ordinary JavaScript string evaluation
and inline scripts remain blocked. This is the WebAssembly-specific allowance
defined by [CSP Level 3](https://www.w3.org/TR/CSP3/#wasm-unsafe-eval), not the
broader `unsafe-eval` allowance. Browser qualification retains unexpected
runtime exceptions, including decoder initialization failures.

The independent source taxonomy critic is
`python3 tests/verify_anatomy_taxonomy.py site/anatomy/data --candidate site/anatomy/data/canonical-catalog.json`.
It checks all 3,190 original source IDs, exact membership sets, conserved
geometry and deliberate identity/geometry/completeness corruptions. Default
adult motion excludes the eight separate pregnancy reference elements.

`node tests/test_anatomy_motion.mjs site/anatomy/data site/motion/data site/human/anatomy-taxonomy.json`
checks immutable source streams, normalized derived weights, category-independent
coordinates, rest-pose-independent binding and paired namespaces.
`node tests/smoke_human_systems.mjs site` independently evaluates original
GLB bytes, compares every derived GPU vertex at several times, checks all
filter draw masks, hidden seek/replay, source preservation, negative palette
corruption, static donor frames and all three navigation surfaces.
`.github/workflows/r258-human-systems.yml` executes this on the exact public
PR head; the main qualification gate repeats it before deployment.

### Structure shape and tissue limits

R259 retains the rigid component correction that prevents bones and compact organs
from being stretched by generic cross-joint weighting. It adds a reviewed axial
blend field for 75 female vessels, airways and ducts, and shared rigid hosts for
eight compact compartment parts. The v3 binding separates the two display modes;
its validator admits continuous skinning only for pinned source IDs and checks
part ownership, finite normalized weights and adjacent axial palettes. Every
used palette still passes the rigid scale/shear guard. The exterior keeps all
nine source influences.

The [source continuity review](../gallery/anatomy-continuity-r259-review.md)
retains the original 35.953 mm gap, the correction, exact source witnesses,
full-source diagnostic and 468-pose stress screen. Shared source points stay
joined. The continuous field remains a kinematic approximation: the broad screen
measures up to 30.4% edge shortening and 15.5% extension. No material law, volume,
contact, pressure or organ-sliding claim follows from those results.

### Optional missing arm references

**Additional female CT arm bones** loads six existing admitted source elements
without increasing the binary asset payload. The two humeri and the paired
radius/ulna references use explicit, morphology-aware segment registrations;
each forearm pair shares a transform. They remain separately identified from
the female atlas and are off by default. The publisher's right ulna is partial.
The [source supplement review](female-ct-upper-limb-supplement.md) records exact
source pins, current geometry and held anatomical surface/contact qualification.
Changing this option preserves the current camera, clip time and system filters.

### Keep the complete displayed assembly

**Prepare visible anatomy and motion (.glb)** creates a file on request. It contains
the selected anatomical structures, current eye direction and materials, the
chosen exterior display, scene context, rig and all clips. Each anatomical part
is a separately selectable node, with original source ID, actor, dataset, system
memberships and attachment metadata. Multiple system memberships never duplicate
a part. Hand, toe and facial masks are baked into the motion channels. The file
carries the binding's fit and tissue-mechanics limitations.

The live model, original source bytes and playback clock remain unchanged. A
filter, detail or source change invalidates the prepared download; changes during
preparation reject the stale result. `tests/test_anatomy_export.mjs` decodes the
actual GLB and compares all exported anatomical vertices against independently
evaluated source palettes. The browser witness downloads the file and compares
its independent readback to actual GPU vertices, including the optional CT bones,
blended tissue and directed eye.
