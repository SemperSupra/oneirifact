# R259 source-reviewed tissue continuity

The original female pelvic-vessel defect is corrected: the right inferior rectal and internal pudendal vein source meshes no longer separate by **35.9529247 mm** at the first sitting pose. The previous field incorrectly let the internal pudendal piece follow the upper leg while the adjoining rectal piece followed the pelvis proxy. The regression reproduces that original displacement using the unchanged earlier attachment and then evaluates the corrected weights.

All **263 exact source-coincidence pairs** in the full male/female diagnostic now remain coincident across the original four-activity, 32-pose screen. Female separated pairs fell from **38 to zero**; all 13 previously continuous male pairs stay continuous. This is an exact source-coordinate transport property. It does not establish missing interfaces, closed vessel lumina, anatomical fit, natural tissue response or physiological contact.

## Bounded correction

The source-reviewed map contains **83 existing female source IDs**, **112 source-interface pairs** and **1,919 exact point witnesses**. Source GLB hashes, original names, per-part vertex/triangle counts and local witness indices are retained. Runtime binding verifies every declared exact coordinate pair before applying the correction. No source vertex or triangle is welded, added, removed or smoothed. Every original registered bind position is unchanged.

| Source scope | Parts | Display motion |
|---|---:|---|
| Trunk and pelvic vessels | 19 | Continuous axial linear blend skinning |
| Lung, hilar and bronchial partitions | 54 | Same continuous axial field |
| Common bile and ventral pancreatic ducts | 2 | Same continuous axial field |
| Two partitions of the left superomedial liver segment | 2 | Shared rigid `spine03` reference host |
| Ligamentum venosum / triangular liver-ligament association | 2 | Shared rigid `spine03` reference host |
| Dorsal, posterior and ventral tongue plus fungiform papillae | 4 | Shared rigid `neck03` reference host |

The eight rigid compartment parts remain shape-preserving. Their common hosts retain an existing source proxy associated with the larger or majority compartment pieces; they are not accepted anatomical pivots. Tongue deformation and tongue-to-jaw behavior remain unmodeled.

Only the **75 explicitly reviewed tissue parts** use up to two adjacent axial source-rig palettes. Their weights are a continuous function of original source height between the existing axial cage anchors. Below the lowest axial anchor they follow `spine05`; limb proximity cannot pull pelvic tissue onto a thigh. Equal source seam points receive identical bind positions, joints and weights, so their posed coordinates coincide for any common palette. The field does not depend on visible systems, chosen organs, camera, current clip or current playback time.

The other original anatomy components retain their previous rigid pose rules. The complete exterior retains all nine admitted skin influences. The whole atlas skin remains a separate rigid reference shell.

## Source closure and safeguards

The checked source graph includes neighbouring reviewed parts that previously happened to use the same joint. Changing only the two endpoints of a failing pair could open another source seam. The generator searches all original female source parts and rejects any exact shared point crossing from the reviewed set into an unreviewed source. It does not automatically enlarge the allowlist.

The v3 binding splits rigid and reviewed continuous geometry into separate draw groups, preserving each system's filter membership. The shared layout validator rejects unknown modes, unreviewed source IDs, changed source identities, incomplete arrays or part coverage, nonfinite/negative/unnormalized weights, extra influence slots, nonadjacent axial blends, limb palettes in the axial field, and rigid vertices that disagree with their declared host. The per-frame palette guard still rejects scale/shear for every palette used by either mode.

## Actual measurements and remaining limits

The full original geometric screen measured **3,182 unique source structures** and **50,912 structure-pose observations**. Every measured rigid edge remains within `[0.999999920, 1.000000070]` of its registered bind length. In that same screen, the reviewed continuous parts have edge ratios `[0.873932457, 1.05764813]` and a maximum per-part relative edge RMS of **3.26536%**.

The broader continuity regression evaluates **468 actor poses**: the short and tall female source models; cartwheel; sit-up; both independent actors in wrestling; and two nonuniform parametric designs at **1.45 m** and **2.00 m**, with opposing torso/leg proportions and spine offsets. All **898,092 reviewed point-pose observations** have zero separation. The old 35.95 mm defect is independently reproduced from the recorded previous rigid proxy. Twelve malformed-source/layout/palette controls fail as intended.

The broader motion screen also exposes the limits of this simple kinematic field. The smallest sampled edge ratio is **0.696030710** (30.40% shortening), the largest is **1.154642354** (15.46% extension), and the largest per-part relative edge RMS is **8.12803%**. The worst RMS and shortening occur in the superior mesenteric vein during the midpoint of the sit-up. These are retained deformation findings, not accepted biological strain. The source-to-exterior cage still uses approximate endcap/stature proxies.

All 75 selected continuous source surfaces fail the prior strict indexed closure gate, so **organ/tissue volume remains unavailable**. No physical volume, material properties, pressure, sliding, collision or contact behavior is inferred. The next mechanics work must use justified tissue compartments and boundary conditions in an established simulation system, with independent deformation and contact evidence. The display correction must not be described as a validated soft-tissue simulation.

## Reproduce

Restore the existing pinned anatomy, adult-design and motion release packs. Then run:

```sh
node gallery/build_anatomy_continuity_map.mjs
node tests/test_anatomy_motion.mjs \
  site/anatomy/data site/motion/data site/human/anatomy-taxonomy.json
node tests/test_anatomy_continuity.mjs \
  site/anatomy/data site/motion/data site/human/anatomy-taxonomy.json \
  continuity-stress.json
node --max-old-space-size=256 tests/anatomy_deformation_diagnostics.mjs \
  site/anatomy/data site/motion/data site/human/anatomy-taxonomy.json \
  anatomy-deformation.json --shared-boundaries
```

The [source map](../site/human/anatomy-continuity-map.js), [runtime field](../site/motion/anatomy-continuity.js), [independent actual-asset regression](../tests/test_anatomy_continuity.mjs) and [machine summary](anatomy-continuity-r259-summary.json) preserve the concrete scope and measured limits. Original and intermediate failure receipts accompany the evidence archive; they are not replaced by the passing continuity result.
