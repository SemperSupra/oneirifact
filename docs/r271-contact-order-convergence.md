# R271 — Source-bound motion contact order convergence

**Source:** Public main 074e7c74c41b17ce268b1bad8868b551f75866a5, original historical R262 PR131 3442aa8d5a36e7efc0944e981dbafa84d76e2fea. Current main retained source-only foundation. 15 candidate paths were examined, with original blobs preserved except two bounded modifications: contact evaluation order in `site/human/activity-motion.js` and exact current-main UX smoke harness adjustment for the additional eight activity entries.

**Root cause hypothesis:** The R262 authored `secondaryMotionIntent` corrects `spine01`, `neck01` and `jaw` *after* support IK has reached a world-space palm normal. A post-IK spine rotation moves the palm frame; the original strict `maxHandNormalError<1e-6` source test therefore fails. Evaluate secondary parent rotation before any world-space arm/contact/foot IK. Preserve the physical status `NOT_SIMULATED` and all original sample poses, 163-joint inverse binds, source weights, source GLBs, and negative tests.

**Scope:** R262 authored locomotion/shower and secondary motion candidates, not accepted realistic anatomy, organ physics, ground forces or pelvic/face contacts. Default forearm twist remains zero because source-exact DQS/wrist axial sweeps worsened skin artifacts. Source changes cannot override independent original R253/R260 or real Chrome render/test failures.

**Qualification:** Standard public free Actions, same-source rig/material restorations, generated actual full-weight GLBs and 22 male/female PNGs, source/morph normal and floor bounds, contact diagnostics. Snapshot RED and failures remain preserved. Main merge only after exact latest-head qualifying CI; no user PR ceremony. DLE: private #245/#242/#167, root #27.
