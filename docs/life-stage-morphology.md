# Life-stage morphology and age semantics

The R260 extension adds actual MakeHuman baby and child target geometry to the
existing adult basis. It keeps chronological age, exterior morphology and
functional capability independent. No clinical age, growth percentile, frailty,
pubertal stage or biological age is estimated.

## Source and supported range

The exact source is MakeHuman revision
[`a8bc2d54ff0ac92e78ff71431b1023eda42bf482`](https://github.com/makehumancommunity/makehuman/tree/a8bc2d54ff0ac92e78ff71431b1023eda42bf482).
Its [age parameter implementation](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/apps/human.py)
defines approximate modeling anchors at 1, 10, 25 and 90 years. This code-level
mapping is more specific than older MakeHuman documentation describing other
ranges. The source's `5.333` interpolation coefficient is preserved, including
the small baby-target contribution at exactly 10 years.

The [source asset license](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/LICENSE.md)
identifies targets and the base mesh as CC0 assets. The intake downloads graphical
target data only. MakeHuman application code is not redistributed.

`gallery/life-stage-source-lock.json` names 24 exact target files with their Git
blob IDs, SHA-256 hashes, lengths, source revision and license. Six files form
each sex/stage combination: three source ancestry-named shape anchors, averaged
with equal weights, and three source muscle/mass deltas. Those historical source
names are provenance; the result is not a fitted individual or an ancestry
classifier. The existing R235/R237 adult compiler uses the same combination
convention and source revision.

`gallery/build_life_stage_basis.py` compiles 16 arrays, each containing all 19,158
source/helper vertices, into 3,678,336 bytes of little-endian float32 data. Its
SHA-256 is
`0880b16df5ed09274872ea3aff543fa46afe672f2bf3dbfd0370d3d48f249a6d`.
The original adult release, its 32 arrays, 13,380 visible vertices, 163-joint rig,
topology and skin weights stay unchanged. The new arrays preserve that same
vertex identity and coordinate convention.

| Morphology age | Geometry behavior | Important limit |
| --- | --- | --- |
| Below 1 year, prenatal or neonatal | No admitted exterior target; no preset | Unsupported source range |
| 1 to 10 | Actual baby/child source-target blend | Approximate authored proportions, not a growth model |
| 10 to 25 | Actual child/young source-target blend | No separate validated pubertal-stage model |
| 25 to 90 | Existing young/old adult basis | Adult design geometry, not clinical age matching |
| Above 90 | Chronological metadata may be recorded separately | No extrapolated morphology |

Adult regional and torso deltas receive the source's young-plus-old weight below
age 25. They are zero at the baby anchor and approximately zero at the child
anchor, then increase continuously toward the adult contribution. Applying full
adult regional deltas to a young child is not treated as a qualified childhood
muscle model. Source child-specific macro muscle/mass targets remain available.

The default stature of a stage preset is the actual visible-body height of the
combined source targets before user scaling. For example, the current original
female/male body presets at the age-1 anchor measure approximately 0.602 m, and
at the age-10 interpolation approximately 1.261 m and 1.357 m respectively.
These are the source design's dimensions, **not recommended or expected heights
for children of those ages**. V2 permits independent stature edits from 0.45 to
2.2 m; that is an authoring range rather than a clinical normal range.

## Schema and runtime contract

Legacy `oneirifact.shared-human-design/v1` remains unchanged and adult-only.
New designs use `oneirifact.shared-human-design/v2` and a nested
`oneirifact.shared-human-morphology/v2`. Existing fields retain their meaning.
`shape.common.age_years` is explicitly **morphology age**. The new `life_profile`
has exactly:

```json
{
  "schema": "oneirifact.human-life-profile/v1",
  "chronological_age_years": null,
  "functional_capability": "unspecified"
}
```

Chronological age may be null or 0–130 years. It does not change geometry.
Capability values are `unspecified`, `independent`, `limited_mobility` or
`assisted_mobility`, chosen explicitly by the author. They are currently metadata;
they do not automatically change strength, balance, posture or gait. The receipt
states that limitation. Age edits never infer impairment.

Navigation stages use a declared product grouping. The adolescence bin is 10–19
inclusive, following [WHO's definition](https://www.who.int/health-topics/adolescent-health).
Other bins are product navigation choices, not universal developmental cutoffs.
The [UN's statistical youth definition](https://www.un.org/global-issues/youth)
uses 15–24 and explicitly acknowledges other definitions. WHO also describes
[functional ability as dependent on individual capacity and environment](https://www.who.int/news-room/questions-and-answers/item/healthy-ageing-and-functional-ability),
and explains the wide variation among people of the same chronological age.

The module `site/human/life-stages.js` exports:

- `loadLifeStageBasis({assetURL})` and `decodeLifeStageBasis(bytes)`: verify the
  exact asset identity and retain private copies behind immutable tokens.
- `ageWeights(morphologyAgeYears)`: the four source anchor contributions.
- `evaluateLifeStageRaw(shape, adultData, lifeBasis)`: full unscaled source/helper
  geometry in the original R237 basis coordinates, coefficients and a receipt.
  `adultData` must originate from the existing verified adult loader.
- `createLifeStageDesign(baseDesign, options, {adultData, lifeBasis})`: an additive
  V2 design using a named stage or explicit morphology age and source-derived
  default stature. `options.heightM` preserves an explicit height. Chronological
  age and capability change only when explicitly supplied in `options`.
- Strict shape, design and life-profile validators, plus `lifeStageDesignReceipt`.

The shared parametric adapter can use the returned `raw` coordinates, then apply
its existing stature/floor transform, helper-derived joint-head refit, inverse
bind rebuild and full-influence transport. The source motion remains an adult
authored clip unless its own provenance says otherwise. A successful mathematical
retarget is not evidence that a child can perform that activity, or that its
contacts, reach, balance, strength or technique are valid.

## Internal anatomy compatibility

`anatomyAgeCompatibility(morphologyAgeYears)` rejects automatic adult-atlas binding
below morphology age 18. With `{explicitAdultReference:true}`, the capability
allows a separately labeled adult reference, with status
`EXPLICIT_ADULT_REFERENCE_NOT_PEDIATRIC`. It still never claims pediatric source
geometry. At ages 18 and above, age-specific internal fit remains unqualified.
The age-18 authoring boundary is an explicit display policy, not a biological
definition of maturity. Each anatomical mesh must retain its original source
identity, donor information, fit receipt and system classification.

## Reproduction and validation

```sh
python3 gallery/build_life_stage_basis.py /tmp/life-stage-source site/human/data --download
node tests/test_life_stages.mjs site site/human/data /tmp/life-stage-evidence
```

The builder verifies every original source file before parsing, checks all vertex
IDs and finite coordinates, and rejects a compiled output hash mismatch. The
module rejects altered/truncated bytes, copied unverified tokens, invalid schemas,
unknown fields, unsupported ages and nonfinite values. Caller byte mutation cannot
change the privately retained basis.

The test compares age-10 and age-25 surfaces at the **same 1 m stature** to falsify
uniform-adult-scaling substitution. Surface RMS differences are approximately
13.71 mm for the female preset and 18.25 mm for the male preset; helper-derived
joint-head RMS differences are approximately 13.63 mm and 18.12 mm. This proves
source-dependent proportion and rig-placement differences. It does not prove
clinical morphology. Adult geometry is independently compared with the original
release evaluator; source-native preset heights, boundary semantics, independent
chronological/capability metadata and anatomy age holds receive explicit checks.

The owner's life-stage reference document informed the task scope. It is private
reference material and is not copied into the public site, source pack or docs.
