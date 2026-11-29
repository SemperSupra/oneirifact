# R260 native motion catalog activation

The active release lock adds the three exact entries from
`r260-motion-release-lock.json`. Publication and anonymous readback of those
three archives must precede activation. Adding them to the browser does not
accept contact, technique, realism or physical simulation.

## Exact catalog contract

| Source family | Packs | Studies | Actors | Video previews |
| --- | ---: | ---: | ---: | ---: |
| Original R253 release | 1 | 17 | 17 | 32 |
| R255 extensions | 3 | 13 | 15 | 13 |
| R260 native studies | 3 | 12 | 17 | 12 |
| Total | 7 | 42 | 49 | 57 |

The 165 named clips have 39 distinct animation names. The exact package IDs
are enumerated by pack in `tests/motion_catalog_contract.mjs`. The gate checks
identities and per-pack membership, not a minimum count. It also matches every
independent oracle product to its locked model path, digest, named clips and
actor count. Duplicate studies or same-count substitutions fail.

`tests/test_source_actor_design.mjs` checks every actor in all seven locked
packs against the source topology, hierarchy, weights and neutral geometry.
It verifies the catalog's model digest before constructing each model. The
existing geometry, topology, joint, unsupported-shape and invalid-actor
negative controls remain in place.

## Recorded diagnostics

All twelve native studies retain `FAIL_DIAGNOSTIC` contact,
`HOLD_AUTHORED_KINEMATICS` realism, `NOT_SIMULATED` physics and `NOT_ACCEPTED`
technique. The measurement panel displays their recorded endpoint and
contact-intent errors, sampled and interpolated minimum skin heights relative
to the reference plane, limb
length drift, joint rotation error, root speed, palm alignment and elbow
ranges. It also displays sampled surface crossing totals. Null contact-intent
measurements are omitted rather than converted to zero.

Contact-intent tracking is distance to an authored target. It does not
establish grip, load-bearing support or physical contact. Crossing totals
count triangle-pair observations over sampled times; they are neither
penetration depth nor a count of physical contacts.

The existing `contact-review.json` remains evidence for its original thirty
studies. New studies use the existing source-evidence fallback, which verifies
the exact `surface-crossing.json` bytes and model digest. The browser gate
checks the new table against every recorded source sample. Generated
activities and revised bodies do not inherit source contact acceptance.

## Reproducible gates

After restoring the seven pinned releases and the pinned human assets:

```sh
node tests/test_motion_catalog_contract.mjs site /tmp/catalog-preflight
node tests/test_source_actor_design.mjs site /tmp/source-actors
python3 tests/motion_reference.py site /tmp/motion-reference
node tests/smoke_motion.mjs /tmp/motion-reference
```

The local preflight covers exact membership, diagnostic values and failure
labels, with replacement, missing-study, oracle-identity and malformed-value
negative controls. It does not claim browser or GPU qualification. The actual
browser gate retains complete-vertex comparisons, ninth-influence and rigid
transform corruption controls, decoded videos, layout and interaction checks.
It additionally checks all 42 source dispositions and the twelve native
diagnostic panels and source surface tables.

The original-pack verifier's 17-study/32-preview contract is intentionally
unchanged. The morphology evaluator's 32-case corner matrix and Activity
Lab's thirteen generated activities are separate fixed contracts. They are
not counts of the restored motion catalog.

## Coexistence with the current MotionScore review

The activation preserves the accepted R261 homepage, generated-activity entry
links, collapsed source collection and MotionScore controls. The exact browser
gate checks both the 42-study catalog and the semantic stair/style review in one
combined tree. Recorded native studies and earlier versions share the collection;
its labels describe both without assigning every R260 recording to the older
archive. All seven releases also remain available in the no-script links.
MotionScore plans retain their separate planned/unsolved status; their presence
does not qualify the source recordings or produce new physical animation.
