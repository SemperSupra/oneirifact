# R258 anatomical deformation review

The first four-weight reference adapter visibly distorted source structures during motion. The corrected adapter preserves the shape of each original indexed connected component through rigid reference attachments. Composite cartilage source IDs can contain components with different reviewed hosts. This removes edge stretching and collapse within a component; it does **not** supply soft tissue mechanics or a continuous anatomical assembly.

The [machine summary](anatomy-deformation-r258-summary.json) records source identities, observed extrema, witnesses, receipt hashes and all 48 female source-coincidence pairs assigned to different joints. Full receipts are reproducible with the commands below and are supplied as qualification artifacts.

## What was measured

The actual pinned `r245-male185flat` and `r245-female155flat` models were evaluated during walking, squatting, sitting and tooth brushing at 0%, 25%, 50% and 75% of each clip: 16 poses per source configuration. Every one of the 2,234 male and 948 nonpregnancy female source structures was measured, including bones, organs, vessels and skin. This is 50,912 structure-pose observations.

The reference for an edge ratio is the **registered derived bind geometry**, not the first frame of an animation. Every unique indexed triangle edge is measured. The reported relative edge-length RMS is `sqrt(sum((posed_length - bind_length)^2) / sum(bind_length^2))`. It is a geometric screen, not material strain, stress or an anatomical tolerance. It does not assess deformation already introduced by the unqualified proxy registration.

The method has synthetic controls: rigid translation/rotation preserves edge lengths and signed volume; uniform scale changes lengths linearly and volume cubically; open and inconsistently oriented surfaces reject volume reporting.

## Observed failure and correction

| Exact source structure | Largest sampled original relative edge RMS | Corrected behavior |
|---|---:|---|
| Male left femur, `FJ3259` | 9.53% | Rigid source-joint attachment |
| Male right femur, `FJ3365` | 10.13% | Rigid source-joint attachment |
| Female left femur, `hra_0405_VH_F_femur_L` | 10.56% | Rigid source-joint attachment |
| Female right femur, `hra_0406_VH_F_femur_R` | 9.86% | Rigid source-joint attachment |
| Male glans penis, `FJ3134` | 257.94% | Rigid source-joint attachment |
| Female left areolar tubercles, `hra_0309_VH_F_areolar_tubercles_L` | 135.11% | Rigid source-joint attachment |

The original worst edge ratio reached 53.97 in the male set and 23.90 in the female set. Some original closed-surface signed-volume ratios became negative. Those are display deformation failures; they cannot be explained as realistic tissue response.

After correction, the largest relative edge RMS across every sampled part was `6.8555e-8` for the male source and `5.2381e-8` for the female source. All measured edge ratios were within `[0.999999920, 1.000000070]`. These residuals are consistent with finite-precision source matrices. Every registered bind position is byte-identical to the earlier adapter, and source geometry, original exterior weights, source IDs, and filter-independent framing remain unchanged.

Every vertex now has exactly one active source-joint influence, constant across an original indexed component. Reviewed exact source IDs map long bones and available male digit bones to named source rig joints. Other structures use an explicitly recorded surface-area-integrated dominant cage-joint proxy. Selecting a display category cannot change this assignment. Full original inventory names and source inventory hashes accompany the exact map in [anatomy-rig-map.js](../site/human/anatomy-rig-map.js).

The original articulated exterior retains all of its original skinning influences. The atlas's whole-body skin is a **separate rigid reference shell**; it must not be presented as the moving human exterior. Other structures spanning several joints are also rigid references, with an explicit continuity limitation.

## Source-palette and gesture checks

The full admitted motion catalog was checked: 30 packages, 153 clips and 1,377 sampled poses, inspecting every joint palette of every actor. The largest orthonormal/affine matrix error was `1.6115e-7`. A runtime guard must also check every displayed pose; source scale or shear stops the rigid anatomy overlay instead of distorting it.

The exact digit map contains 76 male hand/foot bones plus six male long bones, and four female long bones. The focused control test confirms that an open-to-fist change moves the 15 selected left hand source bones; left toe curl moves 14 selected toe phalanges. The opposite side remains unchanged. Anatomical metatarsals follow the foot because the source rig has no separate metatarsal joints. Anatomical metacarpals 2–5 map to the source rig's `metacarpal1`–`metacarpal4` parents. The thumb's source chain includes its metacarpal and its two phalanges. Available female digit bone geometry is absent from this admitted reference; it is not fabricated.

These checks establish the selected source-joint identity and rigid transport. They do not establish that anatomical pivot locations, articular surfaces or grasp contacts match the exterior rig.

## Closure, volume and remaining continuity defects

Only 830 male parts and 337 female parts passed the strict indexed closure/orientation gate. The other 1,404 male and 611 female parts have unavailable volume metrics. The gate requires one connected two-manifold, two oppositely directed incident faces per edge, cyclic vertex links, no degenerate triangles and a nonzero volume denominator. Source seams are not welded or repaired.

Even for an eligible part, the metric is an **algebraic oriented closed-surface volume ratio**. Self-intersections, cavity semantics and filled tissue compartments have not been validated, so enclosed physical organ volume remains unavailable. After correction, eligible ratios ranged from `0.999999863` to `1.000000120` across both datasets. This follows from rigidity and is not evidence of a volume-preserving tissue simulation.

A separate continuity screen matches *exactly coincident original source positions across distinct source IDs*, without a proximity threshold. It found 960 such locations across 13 male ID pairs; those pairs use the same attachment and remain coincident in these samples. The female source had 2,228 locations across 250 pairs. Forty-eight pairs had different attachments.

The largest sampled female separation was **45.63 mm**, between the left femur (`hra_0405_VH_F_femur_L`) and knee articular cartilage (`hra_0311_VH_F_articular_cartilage_of_knee_L`) at the midpoint of the squat. Their registered bind separation was zero. This is a remaining reference-assembly gap. The exact-coincidence screen does not identify whether a pair should be welded, articulate, slide or contact; that requires source identity and compartment review. Absence of coincident source points is also not evidence of valid separation or absence of an interface.

### Subsequent femoral-host correction

The 45.63 mm finding above was measured before the following component correction. [Independent review of all 48 differing-attachment pairs](anatomy-interface-review-r258.json) classified nine as femoral surface/enthesis partitions and one as composite knee cartilage. The other pairs comprise 20 lung/hilar continuities, four bronchial junctions, nine vascular continuities, one biliary/pancreatic junction, two tongue partitions, one liver segment partition and one liver-ligament association. None is an explicit femur–tibia/patella pair that supports interpreting its separation as normal articulation.

The two original cartilage IDs each contain five disconnected indexed components. Exact coordinate witnesses and reviewed source identities support a femoral host for six components. Four have no such source witness and retain explicit held proxy assignments. No source ID, vertex, triangle or registered position is added, removed or changed. Component ownership and hosts are recorded in [anatomy-component-map.js](../site/human/anatomy-component-map.js); 28 exact femoral surface-region IDs receive the reviewed femoral host in the rig map. These are candidate display attachments, not cartilage material mechanics or accepted anatomical pivot fitting.

The focused regression checked all 272 witnessed point-pose observations across the same four activities and found zero separation after correction. The original 948 female source IDs remain intact. A composite source ID is no longer one rigid object when its components have different hosts: receipts and the runtime palette guard enumerate every component separately. The four unmatched components and all unresolved soft tissue interfaces remain visible in the evidence.

## Requirements for the next modeling step

1. Review shared source interfaces and split composite structures into documented anatomical compartments where their source geometry supports it. Assign cartilage, entheses and other bone-bound components to their justified host; preserve explicit articulation interfaces.
2. Establish source-to-target anatomical landmarks, joint centers, segment frames and registration residuals. Current geometric endcap/stature proxies do not qualify atlas placement or a match to any individual's anatomy.
3. Build continuous deformation fields for structures that span joints. Segment vessel/nerve paths and preserve their branching relationships; establish muscle/tendon origins, insertions and sliding interfaces. A single rigid transform cannot satisfy those requirements.
4. For actual soft tissue response, establish suitable volumetric compartments, source-supported constitutive behavior and measured material parameters, then add boundary conditions, contact/collision and a solver with meaningful validation. No stiffness, pressure, damping or density constant is inferred by these diagnostics.
5. Qualify motion across representative morphologies and anatomical configurations, including contact, collisions, tissue continuity and shape/volume behavior. Keep transport, source completeness, registration, articulation and physiology as separate evidence states.

## Reproduction

Restore the pinned anatomy and motion release assets using the existing repository workflow. Then run:

```sh
node --max-old-space-size=256 tests/anatomy_deformation_diagnostics.mjs \
  site/anatomy/data site/motion/data site/human/anatomy-taxonomy.json \
  anatomy-deformation.json --shared-boundaries

node tests/anatomy_rigid_palette_diagnostics.mjs \
  site/motion/data rigid-source-palettes.json

node tests/test_anatomy_digit_controls.mjs \
  site/anatomy/data site/motion/data site/human/anatomy-taxonomy.json
```

The diagnostic streams one draw group's topology at a time and uses typed-array coordinate sorting for the optional shared-boundary screen. Earlier all-atlas topology retention exceeded the local runner memory envelope; the streamed implementation completed successfully with a 256 MB JavaScript heap limit. Full receipts contain model/archive/layer hashes and hashes of the exact diagnostic and runtime source used.

CPU projections of actual walking and squatting vertices accompany the evidence. They show registration and assembly limitations; they are not browser rendering or anatomical acceptance. Public GPU/browser qualification remains a separate gate.
