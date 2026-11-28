# Human anatomy and motion capability review

This review describes the admitted source corpus and implemented controls. It
does **not** establish complete human anatomy, anatomical registration, organ
morphology, physiological behavior or physical realism. Counts below are exact
**source-element / inventory-row counts**, not counts of organs, individual
bones, muscles or independent donors.

The census comes from the pinned `anatomy-display-r257-v4` inventories and
[exact-ID taxonomy](../site/human/anatomy-taxonomy.json), revision
`r258-exact-source-taxonomy-v1`. Motion uses
[`oneirifact.reference-kinematics/v3`](../site/motion/anatomy-motion.js).
[Human demos](human-demos.md) describes the shared navigation, donor frames,
filter behavior and qualification paths; [parametric human](parametric-human.md)
defines the saved-design and retarget contracts.

## Exact primary source census

Each admitted element has one primary system. This table excludes the eight
separate female pregnancy-reference elements from adult motion. The original
inventories contain **2,234 male rows and 956 female rows**; adult motion admits
**2,234 and 948**, respectively. The full original census is 3,190 rows, and the
adult-motion census is 3,182 rows.

| Primary display system | Male reference | Female adult reference |
|---|---:|---:|
| Exterior / skin | 4 | 1 |
| Skeletal | 206 | 57 |
| Muscular | 431 | 22 |
| Connective | 99 | 103 |
| Vascular | 1,035 | 106 |
| Neural | 143 | 314 |
| Lymphatic | 3 | 14 |
| Reproductive | 20 | 58 |
| Respiratory | 102 | 56 |
| Digestive | 124 | 78 |
| Urinary | 6 | 86 |
| Endocrine | 4 | 2 |
| Sensory | 35 | 42 |
| Cardiac | 18 | 9 |
| Other / unclassified | 4 | 0 |
| **Total adult-motion source elements** | **2,234** | **948** |

Inventory SHA-256 identities are recorded in the taxonomy:

- Male: `2167fdb3660c02121125ab030cd17e7cd71a67db8cc24880bf0f5c9bc886aa96`.
- Female: `d4e10c1e6cb0e8bf4896a6870f9a3f05c5e148a9793af748fd213db784865269`.

The count of 206 male skeletal rows must not be presented as evidence of a
complete 206-bone skeleton. Rows can represent parts, aggregates, regions,
surfaces or landmarks. Different segmentation granularity also prevents using
male/female row ratios as comparative anatomical quantities.

### Secondary memberships

Explicit secondary memberships make a structure available in more than one
system filter. Selection is an **OR**: one geometry occurrence per actor is
drawn once when any of its primary or secondary systems is selected. Membership
adds neither geometry nor mass and does not increase the unique source census.

For example, male pancreas `FJ1895` has digestive primary and endocrine secondary
membership; female left ovary `hra_0557_VH_F_left_ovary` has reproductive primary
and endocrine secondary membership. The endocrine filter therefore exposes
four primary plus six secondary male elements, and two primary plus six
secondary female elements. These are mixed-function organ/region associations,
not isolated endocrine tissue volumes. Female papillary heart elements are
muscular primary/cardiac secondary; eye support structures and mammary surfaces
also retain their reviewed secondary associations.

## Coverage by anatomical configuration

`male_reference`, `female_reference` and `UNSPECIFIED` are explicit anatomical
choices independent of gender labels and appearance/presentation controls.
Appearance interpolation changes the exterior basis; it does not generate a
complete intermediate internal anatomy. `UNSPECIFIED` does not silently inherit
a donor from appearance or a previous actor: the user must choose a reference
before organs load. Source actors and customized designs keep separate records.

| Configuration / area | Present in the admitted source | Missing coverage or limit |
|---|---|---|
| Male endocrine | Pineal `FJ1795`, pituitary `FJ1796`, left/right adrenal `FJ3129`/`FJ3130`, plus the secondary memberships above | No separately named thyroid-gland or parathyroid-gland component was found in this inventory. Thyroid cartilage is not a gland. |
| Male lymphatic | Spleen `FJ2561` and thymic lobes `FJ3150`/`FJ3151` | A complete lymph-node and vessel network is not demonstrated. |
| Male mammary / oral | 28 separately named tooth meshes and upper/lower gingiva | Complete dentition is unaccepted. No separately named mammary, nipple, areolar or lactiferous component was found. A whole-skin surface does not supply that component inventory. |
| Female endocrine | Pineal regions `hra_0182_Allen_pineal_body_L` and `hra_0183_Allen_pineal_body_R`, plus pancreatic/ovarian secondary memberships | No separate named adrenal, pituitary, thyroid-gland or parathyroid-gland geometry is admitted. A suprarenal impression on the liver does not supply an adrenal gland. |
| Female skeleton | 57 atlas skeletal rows; six optional separately sourced CT humerus/radius/ulna elements now follow the refitted arm rig | The original atlas still lacks those upper-arm/forearm parts. The CT right ulna is partial in the original publisher source. Full skull/rib cage, hand/foot digits and anatomical surface/contact qualification remain missing or held. |
| Female musculature | 14 ocular/ciliary elements, five papillary heart elements, two rectus femoris elements and one bladder-neck smooth-muscle element | Complete limb/trunk muscle coverage is absent from this selected corpus. |
| Female reproductive / mammary | Uterine/vaginal and ovarian structures; 16 bilateral mammary components, including skin features, ducts/sinuses, lobes, fat and support ligaments | No separately named clitoris, labia, vulva or hymen was found. The separate mammary view repeats these source components and does not add 16 unique elements. |
| Female pregnancy references | Amnion, basal/chorionic plates, placental vessels, two umbilical arteries, cord and umbilical vein | Eight elements remain in a separate reference, excluded from default adult motion; they are not classified as missing adult organs. |
| Both references | Named organ surfaces, vessels, nerves and ocular components, with unequal coverage and display reduction | Completeness of remaining systems is unestablished. Source presence alone does not supply clinical dimensions, attachment mechanics, material laws or physiological function. |

The separate CT registration candidate, historical pelvis, grouped digits and
pineal comparison are source references with their own framing/provenance.
Only the six [reviewed CT arm elements](female-ct-upper-limb-supplement.md) have an explicit optional adult-motion adapter. They retain their separate source identity and provenance, with anatomical fit still unqualified. Other separate references do not automatically fill missing adult-motion anatomy. A shared frame requires recorded source/transform evidence; a matching sex label is insufficient.

## Implemented morphology and activity controls

The [parametric API](../site/human/parametric-human.js) retains the exact R237
equations and verified basis. Supported common controls are age-design 25–90
years, stature 1.45–2.00 m, muscularity and mass-shape coefficients, torso depth,
width, length and taper, and spine posture −10° to 20°. The eleven regional
coefficients are shoulder, upper arm, thigh, calf, back, pectoral, abdomen, hip
width/depth, and upper/lower leg length. Shape coefficients are in `[0,1]`.
These are bounded authoring parameters, not clinical measurements or validated
biological aging/body-composition models.

`evaluateHumanShape()` exposes 19,158 source/helper coordinates and 13,380 visible
vertices. `retargetMotionModel()` and `retargetMotionActors()` refit all 163 joint
heads and inverse binds while retaining neutral joint orientation/roll, 26,756
triangles, all 40,156 positive weights and up to nine influences. Paired designs
derive independently from the unchanged original. Source rotation timing is
reused; root travel scales by leg length while each clip's initial horizontal
scene anchor remains fixed. Animated bone scale, nonconstant nonroot translation
and independently animated body-mesh transforms are explicitly unsupported.

Shoes remain unfitted source geometry; independently animated props retain their
original trajectories. Contacts, reach, balance, self-intersection and organ
shape require new qualification after morphology changes. Anatomy is rebound
to the derived rest rig with a per-actor design hash; this is approximate donor
placement, not sex-specific parametric organ generation. The derived GLB exports
exterior, rig, clips and baked supported pose masks. A separate visible-anatomy export now includes the selected anatomical parts, optional CT references, eye gaze/materials, the chosen exterior display, scene and all clips. Each part becomes a named selectable glTF node with source identity and system memberships; filtering does not recenter it.

## Eyes, face, hands and feet

The [detail API](../site/human/detail-controls.js) distinguishes available source
channels from accepted anatomical behavior.

| Feature | Implemented | Held or absent |
|---|---|---|
| Eye structure | Exact-ID iris, cornea, lens, sclera, retina, choroid and vitreous coverage; optional inspection materials | Complete eye anatomy, orbital fit, optics and accommodation remain unqualified. Geometry-centered per-eye gaze is implemented; source facial units move exterior lids, with lid/globe contact unqualified. Female pupil meshes are named; male source has no separately named pupil mesh. The pupil is an aperture, so this is a representation distinction. |
| Iris appearance | Independent left/right brown, blue, green, gray and hazel choices; API also validates `#RRGGBB`; only exact iris parts change material | No geometry, pigmentation biology or optical response is inferred. |
| Face | Jaw opening 0–25°; left/right blink and brow controls; bounded smile/frown/surprise compositions; 51 admitted source facial units | Eyelid closure/contact, expression realism, dental contact and TMJ mechanics remain unqualified. Brow controls inherit small opposite-side weights. See [source facial and eye controls](facial-and-ocular-controls.md). |
| Hands | Authored/open/relaxed/fist/point/two-finger presets; five independent curl coefficients per hand, applied to source joint chains | Joint ranges, thumb opposition, grasp/contact and sign-language meaning are unqualified. |
| Feet | Independent left/right toe curl −10° to 30°, using source rest axes and existing toe chains | Contact preservation, plantar soft tissue and physiological range are unqualified. No missing atlas bones are fabricated. |

These controls use explicit rest-relative masks after clip evaluation; unselected
channels keep authored motion and reset removes the masks. The
[exact source-to-rig map](../site/human/anatomy-rig-map.js) records reviewed bone
IDs, including male digit mappings, separately from proxy attachments.

## Motion anatomy and continuous tissue requirements

System/structure filters alter draw selection only, preserving donor/body frame,
coordinates, scale and playback. Rigid structures retain source-joint attachments;
reviewed bones and six femoral cartilage components use explicit source mappings.
The other four cartilage components retain their fit hold. Source palettes reject
scale and shear in both rigid and continuous paths.

R259 adds source-reviewed continuous axial skinning for **75 female vessel,
airway and duct elements**, plus shared rigid hosts for eight liver, ligament and
tongue compartment parts. The verified map includes 112 interfaces and 1,919
original point witnesses. Across 468 actor poses, all 898,092 reviewed point-pose
observations remain coincident. In the original full source screen, all 250 female
and 13 male exact-coordinate pairs now remain joined. Source topology and
registered bind positions are unchanged.

This is controlled kinematic deformation. The broader screen retains edge ratios
0.69603–1.15464 and maximum per-part edge RMS 8.12803%; these are not accepted
biological strains. Strict indexed volume is unavailable for all selected
continuous surfaces. Long nerves, unreviewed vessels and muscles can still lose
fit or intersect other tissues. Atlas skin remains a separate rigid shell while
the exterior keeps its full source weights. The [continuity review](../gallery/anatomy-continuity-r259-review.md)
records exact source scope, measurements and remaining limits.

A continuous tissue implementation still requires:

1. Admitted continuous/volumetric geometry with explicit boundaries, adjacency,
   material regions, attachment sites and valid source correspondence across
   morphology; isolated display surfaces are insufficient.
2. Separate constraints for bones, articulated joint interfaces, muscle/tendon
   paths, vessels/nerves, organ capsules/supports and the outer tissue envelope.
3. Declared and calibrated material, mass/inertia and muscle-activation models,
   together with appropriate incompressibility/volume behavior and organ sliding,
   contact, collision, friction and pressure where those behaviors are claimed.
4. A stable time-dependent solver with documented initialization and boundary
   conditions; attachment/contact recomputation after morphology changes.
5. Independent deformation, continuity, penetration, volume, energy and
   convergence checks, followed by comparison against admitted motion/tissue
   observations across the intended activities and configurations.

Current [deformation diagnostics](../tests/anatomy_deformation_diagnostics.mjs)
and [rigidity diagnostics](../tests/anatomy_rigid_palette_diagnostics.mjs) measure
the declared geometric behavior. Algebraic volume is meaningful only where
closure/orientation support it; those diagnostics do not establish tissue
mechanics. [Taxonomy verification](../tests/verify_anatomy_taxonomy.py),
[independent parametric verification](../tests/verify_parametric_human.mjs) and
the [combined](../tests/smoke_human_systems.mjs) /
[parametric](../tests/smoke_parametric_human.mjs) browser witnesses qualify their
specified source, transport and UI contracts on the tested commit. Current
workflow receipts, not this capability inventory, determine execution status.
