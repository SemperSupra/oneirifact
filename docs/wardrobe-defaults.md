# Activity and life-stage clothing

Body Shape Studio and Motion Studio apply conventional masculine/feminine apparel
defaults to the actor's selected presentation. Anatomy, gender label, physical
ability and motion remain separate model inputs. Both presentations can use
flat footwear; exercise and water activities do not inherit a formal heel.

| Activity | Feminine default | Masculine default | Footwear |
| --- | --- | --- | --- |
| Everyday | Casual top and trousers | Casual shirt and trousers | Flats / flat casual shoes |
| Exercise | Adult: cropped T-shirt and leggings; younger: T-shirt and shorts | T-shirt and shorts | Sneakers, or bare feet for floor/support/martial-arts studies |
| Swimming | Adult: one-piece; younger: T-shirt and swim shorts | Adult: swim trunks; younger: T-shirt and swim shorts | Bare feet |
| Blended or younger profiles | Covered T-shirt/shorts for activity; T-shirt/trousers for everyday | Explicit presentation and garment selections remain editable | Activity defaults |
| Heel/stiletto study | Adult feminine presentation may preserve the source study shoes | Flats by default | Explicit source-study selection remains available |

Younger means morphology age below 18 or an independently specified chronological
age below 18. Chronological age zero remains valid metadata; morphology age zero
is outside the admitted source basis and is rejected. These are product authoring
defaults, not universal cultural classifications or physiology. Original
research appearance is an explicit comparison option. Source study downloads,
including earlier footwear stress tests, remain immutable.

## Geometry and scope

`site/human/wardrobe.js` preserves the established separate removable binding.
Its asynchronous `buildWardrobeBinding` defaults to seven pinned source garments
through `source-wardrobe-binding.js`. A complete source body proof and matching
neutral coordinates are required before fitting the original MHCLO mappings.
The garment meshes retain all positive source influences, including vertices
with ten influences across three four-slot sets. See
[source garments and fit evidence](wardrobe-source-and-fit.md) for exact source
IDs, hashes, rights, mapping, layering and remaining fit limits.

The synchronous `buildWardrobe` API remains available as an explicit **Surface
shell preview**. It selects original body triangles, offsets them along source
normals and retains their source weights. It is never silently presented as an
authored garment when source proof fails. The preview's infant romper and shoe
regions remain labeled surface shells. No child-authored sewing patterns are
claimed for the source garments.

Original body vertices, topology, inverse binds, joint hierarchy and animations
stay unchanged. Clothing lives outside the model used by anatomy and contact
inspection. `bodyDisplayMasks` supplies alternate draw buffers only while the
clothing layer is visible; hiding or removing that layer restores the complete
body surface. Source garment layers similarly retain original indices beside a
visible subset. Revised exports clone wrappers, preserve original index accessors,
and carry source identities and full weights without altering the live model.

The source choices provide actual flat shoes/socks and sneakers/socks. The display hides original rigid footwear
when replacement clothing is active. This does not solve heel-calibrated source
trajectories, sole stiffness, foot pressure or planted-contact constraints. New
generated activities use their own support intent and diagnostics; old source
clips retain their recorded contact limitations.

Cloth drape, garment/body collision, fabric thickness under compression, shoe
last construction, tread and force response are not simulated. Surface offset
does not prove that clothing avoids penetrations during every pose. Anatomy
inspection hides clothing along with the exterior when transparent/hidden
context is selected. The clothing toggle preserves body geometry, pose, camera and anatomical filters.
The shared visibility preference follows the design between both editors. Revised
body, activity and anatomy exports record visibility; hidden clothing is omitted
from their mesh sets. Source masks remove the large omitted-mask patches but
deep squat waist/thigh fit and some small garment boundaries still need refinement.
The explicit shell preview follows exterior triangles and retains its separate
limitations; neither path proves collision-free motion or footwear contact.
The revised export includes fitted clothing only when it is visible; original downloads continue to identify their unchanged producer.

`tests/test_wardrobe.mjs` retains the original shell API regression coverage.
`tests/test_source_wardrobe_binding.mjs` checks source garments on original and
revised male/female, younger/older and paired bodies, independent full-weight
GLB replay, exact source index recovery, strict body proof and reversible masks.
Activity Lab browser tests keep the current controls, scan cancellation and
camera/pose behavior under the asynchronous source fit. The full-vertex GPU
oracle identifies source garment primitives independently from body primitives.
