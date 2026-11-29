# Activity and life-stage clothing

Body Shape Studio and Motion Studio apply conventional masculine/feminine apparel
defaults to the actor's selected presentation. Anatomy, gender label, physical
ability and motion remain separate model inputs. Both presentations can use
flat footwear; exercise and water activities do not inherit a formal heel.

| Activity | Feminine default | Masculine default | Footwear |
| --- | --- | --- | --- |
| Everyday | Casual top and trousers | Casual shirt and trousers | Flats / flat casual shoes |
| Exercise | Fitted sports top and shorts | Sports T-shirt and shorts | Trainers, or bare feet for floor/martial-arts studies |
| Swimming | One-piece swimwear | Swim trunks | Bare feet |
| Under two years | Romper | Romper | Bare feet |

Aquatic designs below age two use a covered one-piece. These are product authoring
defaults, not universal cultural classifications or physiology. Original
research appearance is an explicit comparison option. Source study downloads,
including earlier footwear stress tests, remain immutable.

## Geometry and scope

`site/human/wardrobe.js` creates fitted shells from a subset of the exact exterior
triangles, offsets them along normalized source normals and retains every one
of the three original skin-influence sets. Per-garment source vertex mappings,
shell offsets and actor identities are included in the revised GLB. Source body
vertices, topology, inverse binds, joint hierarchy and animations are unchanged.

Shoes are flat fitted surface shells. The display hides original rigid footwear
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
from their mesh sets. Fitted shoes still expose the source toe outline and garment
boundaries follow mesh triangles; these are inspection shells, not finished apparel.
The revised export includes fitted clothing only when it is visible; original downloads continue to identify their unchanged producer.

`tests/test_wardrobe.mjs` checks actual source identity, all retained weights,
geometric offsets, age/activity default selection, adversarial inputs and
replayed exported body geometry. Browser qualification additionally checks the
actual clothing shader against CPU evaluation.
