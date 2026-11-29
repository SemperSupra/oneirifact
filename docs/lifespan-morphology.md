# Source-backed life-stage morphology

R260 adds the actual MakeHuman baby and child target families to the existing
adult browser basis. Every exterior and helper vertex uses the same source age
blend before stature alignment and the 163-joint refit. The old adult release
and all v1 designs retain their exact original arithmetic.

## Independent authoring coordinates

| Input | Range | Meaning |
| --- | --- | --- |
| Morphology age | 1–90 years | Approximate source age blend across baby, child, young and old targets |
| Chronological age | Optional, 0–130 years | Separate metadata; does not force body shape or assign capability |
| Stature | 0.45–2.20 m | Requested visible rest height before deliberate posture |
| Functional capability | Unspecified, independent, limited mobility, assisted mobility | Metadata; no automatic activity difficulty or strength assignment |
| Habitus and regional shape | Existing bounded controls | Explicit source-target coefficients; adult regional targets attenuate with the adult source age weight |
| Anatomical configuration | Unspecified, female reference, male reference | Independent source reference selection |
| Presentation | Feminine, masculine, blended | Explicit appearance and clothing defaults |

The seven supported stage presets are toddlerhood, early childhood, middle
childhood, adolescence, early adulthood, middle adulthood and late adulthood.
Infancy is visible as a source gap: the admitted geometry begins at the source's
one-year endpoint. A chronological age below one year can be recorded, but it
never creates or certifies infant geometry. The stage bins are navigation aids,
not universal biological boundaries or growth percentiles.

## Source identity and schema

`gallery/life-stage-source-lock.json` pins the public MakeHuman revision
`a8bc2d54ff0ac92e78ff71431b1023eda42bf482`, 24 CC0 target files and the matching
19,158-vertex base. `gallery/build_life_stage_basis.py` verifies input hashes,
Git blob identities and asset license headers, then constructs the 16-array
supplement. Its 3,678,336-byte binary must hash to
`0880b16df5ed09274872ea3aff543fa46afe672f2bf3dbfd0370d3d48f249a6d`.
The browser verifies that identity before retaining any source data.

Saved designs use `oneirifact.shared-human-design/v2`, with shape
`oneirifact.shared-human-morphology/v2` and a separate
`oneirifact.human-life-profile/v1`. The adapter supports both v1 and v2; it does
not silently interpret an old adult design as a younger body. No second v2
schema or scaled-adult child proxy is shipped.

All 13,380 visible vertices, 26,756 triangles, 19,158 visible/helper vertices,
163 joints and 40,156 positive skin influences retain their source identities.
The retargeter rebuilds joint-head translations and inverse binds, retaining
source joint orientations and original animation timing. New authored studies
are regenerated on the revised rig. Retargeting does not qualify reach,
balance, contacts, props or skill suitability for that body.

## Clothing and anatomy

Clothing and footwear are separate render and export geometry. The same toggle
works in Body Shape Studio and Motion Studio. It changes neither the underlying
body nor the camera, rig, current pose, anatomical filters or animation clock.
Visibility is recorded in revised exports; hidden clothing is omitted from the
exported mesh set. See [wardrobe defaults](wardrobe-defaults.md) for garment scope.

The available internal atlas depicts adults. Automatic binding is held for a
morphology age below 18. An explicitly selected adult comparison is labeled as
such and records that choice in its receipt. No pediatric organs, developing
teeth, skull sutures, growth plates, pubertal development, pregnancy changes or
tissue mechanics are produced by the age slider. Adult age-specific internal
fit also remains unqualified.

## Qualification

After restoring the adult and motion releases, build the supplement with:

```sh
python3 gallery/build_life_stage_basis.py SOURCE_CACHE site/human/data --download
node tests/test_life_stages.mjs site site/human/data SOURCE_REPORT.json
node tests/test_lifespan.mjs site OUTPUT_DIRECTORY
```

The first witness tests actual target reconstruction, source age blending,
fixed-stature child/adult proportion differences, immutable asset pins and
negative inputs. The second compares the unchanged adult evaluator exactly,
checks all supported stage presets against independently evaluated helper
coordinates, derives every joint head, retargets real source activities and
reopens exported GLBs to compare posed vertices. Browser witnesses separately
exercise UI controls, transferred v2 designs, layer visibility and camera/pose
invariance. Passing those tests establishes the specified numerical and UI
behavior; biological development and contact acceptance remain separate.

## Reference context

- [Pinned MakeHuman source](https://github.com/makehumancommunity/makehuman/tree/a8bc2d54ff0ac92e78ff71431b1023eda42bf482)
- [WHO child growth standards](https://www.who.int/tools/child-growth-standards/)
- [WHO motor-development milestones](https://www.who.int/toolkits/child-growth-standards/standards/motor-development-milestones)
- [WHO healthy ageing and functional ability](https://www.who.int/news-room/questions-and-answers/item/healthy-ageing-and-functional-ability)

These references support separating size, source morphology and functional
capability. They do not validate this mesh as a clinical growth model.
