# Bounded source-surface motion refinement

The first canonical R260 source run, `46209762453` at
`109cf737d66f8d2fdbcc87387694d3109d029c75`, preserved the original source skin and
transported it correctly, but exposed large authored-pose defects. The visible
fist variant had 8,971 same-hand crossing triangle pairs over nine samples.
Breaststroke had 4,152 opposing-hand crossing pairs and additional hand/head,
arm/head and opposing-arm crossings. These are sampled triangle-pair counts,
not penetration depths, contact forces or anatomical diagnoses.

## The two changes

The fist pose's former 90°/80°/35° additional finger curl and 85% source-derived
thumb adduction folded the thumb web and finger bases through the original
source skin. The replacement uses a bounded 80°/45°/20° partial curl and 25%
thumb adduction. Each amount remains relative to the source-derived flat digit
pose. The wrist/palm orientation, rigid original bones, original weights and
source support calibration are retained. The calibration remeasures the actual
knuckle and full-hand surface for the revised angles; it does not assume a
joint target is a support contact.

This is a partial curled-fist support study. Complete closure, deformation of
the finger bases and safe loading remain unaccepted. A shallower 60°/40°/20°
candidate reduced hand crossings further but raised the actual knuckle patch
away from support. It was rejected instead of relabelling fingertip support
as knuckle support. Finger spreading trials did not materially improve the
remaining source folds and were not added.

Breaststroke previously placed each wrist only 0.035 arm lengths from the body
centreline. That brought the actual hands through one another, and the original
recovery trajectory also crossed the head region. Each wrist now follows its
own lane 0.8 measured source wrist-to-middle-MCP lengths from the centreline.
The glide and forward recovery run anterior to the face, using the original
shoulder and arm measurements. The in-sweep, recovery, kick, glide and cycle
timing remain explicit authored curves. No source mesh, bind, skin weights,
material physics, force, collision response or fluid model is introduced.

`hand_frame` now retains the exact wrist, index, middle and little MCP anchors
already supplied by the source rig. This makes the hand-lane dimension depend
on the actor's original hand, instead of a fixed distance or a gender label.
The three admitted morphologies are actually evaluated; arbitrary novel hand
proportions have not acquired a fit or collision guarantee.

## Same-runtime source geometry counterexamples

`tests/native_r260_surface_refinement.py` evaluates the complete original skin
before and after the change at 20 phases per activity, including phases between
the public nine-sample audit and both recovery knots. It restores the previous
pose formulas and recomputes their original source support calibration. The
before and after measurements therefore use the same original vertices,
triangle IDs, complete weights, native runtime and strict triangle checker.
The superseded failures must reproduce before the candidate can pass this
bounded regression gate.

Local Blender **4.3.2** produced these diagnostic results. Pinned public Blender
5.2.4 must regenerate the authoritative products before activation.

| Source case | Activity | Targeted crossing pairs before | After | Remaining total self-crossing pairs after |
| --- | --- | ---: | ---: | ---: |
| Female, 1.85 m | Curled-fist support | 19,799 | 3,379 | 4,429 |
| Female, 1.55 m | Curled-fist support | 19,701 | 3,360 | 4,410 |
| Male, 1.55 m | Curled-fist support | 18,841 | 3,538 | 4,022 |
| Female, 1.85 m | Breaststroke | 13,645 | 0 | 4,339 |
| Female, 1.55 m | Breaststroke | 13,747 | 0 | 4,340 |
| Male, 1.55 m | Breaststroke | 10,735 | 0 | 3,218 |

For fists, the targeted category is self-crossing within each hand. For
breaststroke, it includes opposite-hand, opposite-arm and hand/arm against the
audit's head/face-or-other-source-joint influence region. Those influence
categories are bookkeeping based on the original rig weights, not complete
anatomical tissue labels. The saved reports retain the original source triangle
and vertex indices and world-space intersection witnesses.

All three actual knuckle patches remain within the existing 8 mm source support
diagnostic at all 20 phases; no evaluated whole source skin falls more than the
existing 3 mm bound below the ground plane. These bounds establish a regression
check, not physical contact or clinical exercise acceptance. The remaining
finger-base/metacarpal folds cannot be admitted from a large count reduction.

## Dense local export checks

The revised female 1.85 m clips were also produced using the full native
endpoint-spanning key cadence, saved/reopened, and GLB-reimported at every
between-key midpoint. The worst corresponding source-vertex replay errors were
1.228 µm for fists and 2.539 µm for breaststroke, within the unchanged 50 µm
transport bound. A separate independent all-slot GLB decoder matched all body
and rigid-context vertices at the retained probe within 1.30e-15 m.

An independent comparison against the pinned original bind archive confirmed
every source attribute, original index, inverse-bind accessor, all 163 bone
names/order/hierarchy and rest transforms remained identical. Each actor still
has 13,380 vertices, 26,756 triangles and all nine positive source influences.

At the nine full-clip audit times the revised local fist export has 1,544
same-hand crossing pairs, plus arm and foot folds; contact remains
`FAIL_DIAGNOSTIC`. The revised local breaststroke export removes the targeted
crossings but still has 1,992 self-crossing pairs and 42 foot/water-reference
crossings. The water perimeter is a visible rigid scene marker, not a fluid
contact surface. Those scene intersections remain in the delivered evidence.

## Reproduce the bounded native gate

```sh
blender -b --threads 2 --python-exit-code 1 \
  --python tests/native_r260_surface_refinement.py -- \
  /absolute/exact-source-inputs /absolute/refinement-evidence
```

An optional `--case=female185flat`, `--case=female155flat` or
`--case=male155flat` bounds one run. `surface-refinement.json` retains both
variants, every measured phase, actual source support patches, source hashes,
triangle witnesses and remaining failures. The result name deliberately says
`PASS_BOUNDED_REDUCTION_WITH_REMAINING_FAILURES_HELD`, not contact PASS.

The original canonical failing products and all local candidate trials remain
separate evidence. No archived provider payload is overwritten. The standard
source-identity, dense native replay, independently decoded video, original
notices and exact artifact intake gates still apply to regenerated products.
