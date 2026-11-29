# Source garments, body-relative fit and activity defaults

R260 adds seven actual garment meshes, with original MakeHuman MHCLO correspondence data and complete skin weights. They are fitted to the same 19,158 source body/helper vertices used by the parametric human, then animated with that actor's existing skin palette. Changing clothes does not change the human's scale, rig, anatomical coordinates, time or camera. These are kinematic garment meshes; cloth dynamics, textile performance, shoe-ground contact and clinical fit are not qualified.

## Admitted sources and rights

The [official MakeHuman system pack](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html) identifies its graphical assets as CC0. Each selected OBJ and MHCLO also carries an explicit September 2020 CC0 release notice naming Data Collection AB, Joel Palmius and Jonas Hauquier. The [Pants 03 pack](https://static.makehumancommunity.org/assets/assetpacks/pants03.html) and [Underwear 03 pack](https://static.makehumancommunity.org/assets/assetpacks/underwear03.html) supply the two selected Mindfront swim garments; their individual source OBJ/MHCLO headers explicitly identify **Mindfront (Sweden), CC BY 4.0**. The upstream asset-repository links currently return 404; the official pack mirror is the acquired source.

| Original source asset | Geometry | Vertices | Triangles | Positive skin influences | Maximum per vertex | License |
|---|---|---:|---:|---:|---:|---|
| `male_casualsuit04` | T-shirt and trousers | 1,696 | 3,240 | 7,877 | 10 | CC0-1.0 |
| `female_casualsuit01` | T-shirt and trousers | 2,197 | 4,236 | 10,494 | 10 | CC0-1.0 |
| `female_sportsuit01` | Cropped T-shirt and leggings | 1,797 | 3,436 | 8,159 | 10 | CC0-1.0 |
| `shoes01` | Casual flat shoes and socks | 1,722 | 3,320 | 4,105 | 9 | CC0-1.0 |
| `shoes05` | Sneakers and socks | 1,594 | 3,064 | 3,927 | 9 | CC0-1.0 |
| `mindfront_male_swimming_trunks_01` | Swimming trunks | 395 | 728 | 1,606 | 9 | CC-BY-4.0 |
| `mindfront_f_one-piece_swimsuit_01` | One-piece swimsuit | 3,438 | 6,676 | 20,268 | 9 | CC-BY-4.0 |
| **Total** | **Seven original assets** | **12,839** | **24,700** | **56,436** | **10** | Per source |

The compiled asset is `wardrobe-r260.bin`, **1,688,100 bytes**, SHA-256 **`71859d2e40a22fa2d5e0692885d638f95a39cb4b7a22197039282c88d9525b9b`**. The source lock pins all 23 selected graphical files by byte count and SHA-256, as well as ZIP member offsets, compressed sizes and CRCs. Only these members are requested through bounded byte ranges. **No archive-wide content hash is claimed**: the complete archives were not downloaded. The archive URL, size, ETag, last-modified observation and acquisition limitation remain in the receipt and exported primitive extras.

For CC BY attribution, display and retain: **“Swimming trunks and one-piece swimsuit by Mindfront (Sweden), CC BY 4.0. Adapted for body-relative fit, triangulation, complete skinning and plain display materials.”** Link to the individual pack source above and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). CC0 source credit and its [license link](https://creativecommons.org/publicdomain/zero/1.0/) are also preserved. The geometry retains original source vertex IDs; quad faces become `(0,1,2)` and `(0,2,3)` triangles. Source texture images are not included. The plain display colors do not claim the appearance or textile properties of the source textures.

## Geometry and complete weight transfer

The independent compiler implements the [documented MHCLO mapping](https://github.com/makehumancommunity/mpfb2/blob/master/docs/fileformats/mhclo.md): three source helper coordinates with the original mapping coefficients, plus an offset whose axes scale using the original MHCLO reference pairs and denominators. The runtime helpers are X, Y-up, Z-forward metres. Source MHCLO offsets and scale denominators are decimetres. The conversion is therefore `offset * 0.1 * axisScale`; there is no extra Y/Z swap, separate bounding-box fit or centering step.

Geometric mapping coefficients can be negative; their exact float32 source values are retained. Source decimal coefficient sums differ from one by at most approximately 1e-5. The translated-coordinate test allows only that source rounding effect (20.27 micrometres under a two-metre translation). Uniform scale changes multiply both helper coordinates and offsets together; the tested factor-of-two output agrees exactly in float32.

Garment correspondence reaches helper indices above the body's 13,380 visible vertices. Consequently the compiler uses the **full** pinned `makehuman/data/rigs/default_weights.mhw` at MakeHuman revision `a8bc2d54ff0ac92e78ff71431b1023eda42bf482`, SHA-256 `0f3641d651ae3d00ad6b4ccee43142edb109d3bd909d27d9e4139ef1beed8625`. This covers all 19,158 vertices with 57,107 positive influences, at most twelve per vertex. Per-vertex normalized visible weights match all 40,156 weights of the admitted R237 body exactly.

For clothing without custom weights, all positive products of a geometric correspondence coefficient and normalized source helper weight are accumulated by bone, then normalized. Negative geometry coefficients remain in the position equation but do not create negative skin weights. This explicitly differs from the original application's optional 1e-4 transfer cutoff: **the compiler applies no positive-weight threshold and no influence-count truncation**. The two shoe assets instead retain all positive normalized weights from their own original MHW files. Empty obsolete shoulder groups in those files contain no influences and do not introduce nonexistent joints.

The runtime resolves canonical source bone names against the actual actor palette, so a palette permutation or actor name prefix cannot rebind a shoe to the wrong bone. All three four-slot sets remain present. Original body topology, hierarchy and weights continue to use their existing strict identity gate.

The connected components are derived from the actual OBJ face graph. In `male_casualsuit04`, component 0 is the 810-vertex T-shirt; component 1 is the 886-vertex trousers. The covered sport/swim presets combine that original T-shirt component with the original Mindfront swimming trunks. The top is not relabeled a rashguard, and the source shorts identity remains visible. The full outfit's deletion mask is **never applied indiscriminately to a component subset**, since it could hide body regions that the selected garment no longer covers. The specifically reviewed T-shirt partition described below is available for that component. Whole garments retain their original visible-body deletion mask as a separate return value. Consumers decide rendering visibility; the body mesh itself is not destroyed or renumbered.

### Source coverage and the reviewed T-shirt partition

The original source renderer treats deletion masks as **display visibility**. At the pinned MakeHuman revision, [`core/guicommon.py`](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/core/guicommon.py) (`changeVertexMask`, SHA-256 `49fe8207c3b360e54826e2ca8106cec663e525aa6b73308fe0a77af45e9b036e`) retains a face if any defining vertex remains visible. [`plugins/3_libraries_clothes_chooser.py`](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/plugins/3_libraries_clothes_chooser.py), SHA-256 `9abb82b06b47a2acdf4aa71c38b8fe887eb792b9666bde35e3a3195049b6d2d8`, accumulates the original garment `delete_verts` lists and applies them to the body. Thus a source face is hidden only when **all** its vertices are covered. All 13,378 visible source quads in R237 are represented by exact consecutive triangle pairs `[a,b,c,a,c,d]`. Hide both triangles only if all four source quad vertices are covered; testing each triangle separately would change the boundary behavior.

`wardrobe-coverage.js` supplies a narrowly reviewed mask for the isolated T-shirt component. `gallery/derive_wardrobe_component_coverage.py` first fits both original outfit components to the exact hm08 base/helper array from the pinned R237 basis, then classifies only the original **2,544** masked visible-body vertices by closest component triangle. Triangle-interior projection and all three clamped edges are checked. A vertex belongs to the T-shirt mask only if its squared distance to that component is lower by more than 1e-10 m²; ties are retained visibly. This produces **1,354** original source body vertex IDs, SHA-256 `79249f93a121723ca4a39e5c14e3101aaec9fd83701af28e8ab5978996f90a5a` over little-endian uint16 IDs. The original source mask is never expanded. The result uses stable body vertex identities across morphology and is explicitly labeled a derived component partition, not an untouched author-supplied standalone T-shirt mask.

The compiler consumes pinned body basis `ac1337a7…` and wardrobe asset `71859d2e…`; the generated receipt retains both complete hashes, original mask identity, selection rule, source component and bounds. Runtime admission checks the wardrobe hash and verifies every partition ID still belongs to the original full-garment mask. Across the twelve age/sex/stature cases, every selected body vertex stays inside the fitted T-shirt component bounds, including the lower hem, sleeves and neckline; the mask never reaches the uncovered legs, hands or head. This conservative coordinate/boundary check supplements visual review, and does not qualify collision-free cloth motion. Other unreviewed component subsets receive no guessed coverage mask.

```sh
python3 gallery/derive_wardrobe_component_coverage.py site/morph/data/basis.bin site/human/data/wardrobe-r260.bin site/human/wardrobe-coverage.js
```

Initial actual-browser images exposed skin patches through the original source garments when their source masks were omitted. The intended consumer applies the admitted masks to a separate draw/export index selection, while keeping the original body vertex arrays and triangle index array available. The complete original indices remain recoverable in exported visibility metadata. This restores the source display recipe; it is not a substitute for fabric collision or soft-tissue mechanics.

### Original garment layering and recoverable visibility

The source recipe also masks lower garments. The pinned clothes chooser sorts by original `z_depth` and source UUID, then processes the order in reverse. The selected casual/sport outfits use depth 50, trunks 47, the one-piece 39, and both shoe assets 5. The complete `delete_verts` lists include helper vertices above the visible-body range; retaining only the visible-body IDs would omit the source information needed to suppress socks beneath trousers. `gallery/build_wardrobe_surface_metadata.py` recovers these exact full masks and depths from the pinned MHCLO files, verifies every original OBJ quad against the compiled geometry, and emits `wardrobe-surface-metadata.js`. The binary geometry asset remains byte-identical.

For each lower garment, [`shared/proxy.py`](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/shared/proxy.py), SHA-256 `a83091c0677eb714b04f32e0be5e870241f135ecaf27ab935629319a6204a5ff`, transfers accumulated coverage through its original correspondence. A direct single-reference garment vertex follows that reference. Other garment vertices are covered when at least two of the three references are covered. Both triangles of an original garment quad disappear only when **all four** quad vertices are covered. This is the same native source display rule, with stable source topology; it is not a spatial collision solver. The source method paths, revisions and hashes remain in each affected surface receipt.

For the selected T-shirt component, the existing reviewed partition extends to **2,237** original body/helper IDs, SHA-256 `b6d9e008b0714db61898b6b950b43999813548b6b3daaaca6beec32ee167aedf`. Its **1,354** visible-body IDs are exactly unchanged. Every selected helper ID remains inside the original full outfit mask. Other partial garments do not acquire an inferred full-outfit mask.

The independent native witness executes the pinned original `transferVertexMaskToProxy`, `getClothesByRenderOrder`, `updateFaceMasks`, and `getFaceMaskForVertices` methods from a test cache. All eight normal outfit/footwear combinations agree exactly. Feminine trousers and leggings hide **53 original sock quads per ankle**, resolving the observed sock patches at trouser hems. Boundary quads with only three covered vertices remain visible. Removing the upper clothes restores the complete original socks. Reversing selection order leaves the result unchanged because source layer order is authoritative.

Affected meshes retain original `indices` and use a separate `displayIndices` array. Export records the original garment index accessor under `oneirifact_surface_visibility`, separate from `oneirifact_body_visibility`. Re-import restores the original arrays and the visible subset. A programmatic selection of all seven garments is also tested: it fully occludes eight components. These components retain all original geometry in memory and are marked `displayHidden`; export omits their primitives and records this visibility scope explicitly. It does not create invalid zero-count glTF accessors or claim that omitted source components are embedded. All eight normal selections retain nonempty components.

```sh
python3 gallery/build_wardrobe_surface_metadata.py SOURCE_CACHE site/human/data/wardrobe-r260.bin site/morph/data/basis.bin site/human/wardrobe-surface-metadata.js --check
node tests/test_wardrobe_visibility.mjs site EVIDENCE_DIR SOURCE_CACHE
node tests/test_wardrobe_motion.mjs site EVIDENCE_DIR
```

Actual browser review confirms the large casual skin patches, swimsuit torso patches, and feminine casual ankle sock overlap are removed by the source recipes. Deep squat waist/thigh boundaries still require fit refinement; source visibility masks do not establish collision-free clothing during all movements. The evidence distinguishes those residual fit limitations from geometry, weight transport and export correctness.

## Defaults and independent authoring fields

Defaults use explicitly selected presentation and activity. They do not infer gender identity from anatomy or overwrite a user-selected garment.

| Activity | Default outfit | Default footwear |
|---|---|---|
| Casual | Presentation-specific T-shirt and trousers; blended uses the covered masculine-source cut | Casual flats and socks |
| Fitness | Feminine adult: cropped T-shirt and leggings; otherwise T-shirt and shorts | Sneakers and socks |
| Floor/gymnastics/grappling | Same coverage rule as fitness | Barefoot |
| Swimming | Feminine adult: one-piece; masculine adult: trunks; blended or younger: T-shirt and shorts | Barefoot |
| Footwear study | Casual coverage, unless explicitly changed | Adult feminine presentation preserves the source study; masculine, blended or younger profiles use casual flats |

An explicit outfit or footwear choice always wins, including cross-presentation styling and the “Keep source footwear study” option. Automatic casual, exercise and swim defaults never introduce stilettos. A heel/stiletto study preserves original shoes automatically only for an explicitly feminine adult presentation; gender identity alone does not choose shoes. If the source clip used heels, changing the displayed footwear does not correct the source contact motion; that limitation remains in the receipt. A body with morphology age under 18, or an explicitly supplied chronological age under 18, receives the younger default coverage and flat study footwear. Chronological age remains separate from morphology and functional capability.

There are **no child-authored patterns in this admitted set**. The actual source garments are mapped to younger source helper geometry, which demonstrates geometric fit propagation but does not qualify pediatric clothing design, sizing, comfort or collision. Native cloth mechanics, material responses and age-specific clothing patterns remain future work. Casual flats are not labeled running shoes. The covered swim top is a T-shirt geometry, not a tested aquatic garment.

## Consumer API

```js
import {loadWardrobeAssets, fitWardrobeAssets, sourceActorDesign}
  from './wardrobe-geometry.js';
import {resolveWardrobeProfile} from './wardrobe-profile.js';

const wardrobe = await loadWardrobeAssets({assetURL});
const source = await sourceActorDesign(actor, originalModel, skinIndex, basis,
  {lifeBasis});
// A held source returns design:null and shape:null; do not guess helpers.
const selection = resolveWardrobeProfile({
  design, activity: 'fitness', outfit: 'auto', footwear: 'auto',
  sourceFootwear: actor.footwear
});
const binding = fitWardrobeAssets(wardrobe, {
  helpers: evaluatedShape.helpers,
  jointNames: model.skins[skinIndex].joints.map(i => model.doc.nodes[i].name),
  skinIndex, nodeIndex: body.node, selection
});
// Append after the strict body refit; retain the original model for reapplication.
// binding.meshes, binding.coveredBodyVertices and binding.receipt are separate.
```

Each mesh has `motionRole: 'SOURCE_MAPPED_WARDROBE'`, plus the same value in `exportExtras.oneirifact_motion_role`. Anatomical body bounds and source-body proof exclude only this role. A wardrobe change must never refit organs using garment dimensions. Export extras preserve source license/attribution, member hashes, archive identity, original vertex IDs, derived skinning method and the material/physics limitations.

`sourceActorDesign` first invokes the full source topology, hierarchy and individual-weight identity gate. It then matches all 13,380 actual neutral body positions against a source-basis reconstruction with a 2e-6 m tolerance. Declared source shapes are candidates, not proof. Legacy athletic and narrowly sourced older-adult candidates are accepted only after the same complete position check. The older source profile comes from `r245-maleolderflat/producer-receipt.json`, SHA-256 `78e026adf9d0fe65118cf52bff32296249f5ef98e3a856af98b278aba0a85157`. A failed match returns `HOLD_SOURCE_HELPERS_UNRESOLVED`.

## Reproduction and evidence

```sh
python3 gallery/build_wardrobe_assets.py SOURCE_CACHE site/morph/data/rig.json site/human/data --download
node tests/test_wardrobe_profile.mjs
node tests/test_wardrobe_geometry.mjs site site/human/data EVIDENCE_DIR SOURCE_CACHE
node tests/test_source_actor_design.mjs site EVIDENCE_DIR
```

The geometry test expects the independently compiled `life-stage-basis.bin` alongside the wardrobe asset. Its optional native witness fetches only the pinned original `makehuman/shared/proxy.py`, SHA-256 `a83091c0677eb714b04f32e0be5e870241f135ecaf27ab935629319a6204a5ff`, to a test cache. It executes the original `TMatrix.getMatrix` and `Proxy.getCoords` methods by AST extraction with NumPy, against the exact original MHCLO inputs and the same helper arrays. The application source is not copied into this repository or production bundle.

The initial module-absent test was red. Qualification covers twelve male/female age/stature cases, ages 1, 10, 30, 75 and 90, including 0.45 m and 2.2 m independent stature extremes. All **154,068 fitted source vertices** agree with the original upstream methods within **5.96043e-8 m**. Complete garment motion and GLB readback at 1.45 m and 2.0 m during the squat agree exactly; deleting the third influence set produces a **12.814 mm** discrepancy, so the test detects dropping ninth/tenth influences. The source-helper resolver matches all **32 actors** in the four existing catalogs at a maximum coordinate error of **1.1921e-7 m**, with negative controls for altered geometry, topology, bone identity and wrong stature.

These are source identity, mapping, full-weight transport and export checks. They do not prove collision-free motion, material mechanics, clinically realistic age/body fit or physical footwear contact.
