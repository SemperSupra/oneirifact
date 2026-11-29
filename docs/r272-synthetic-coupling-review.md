# R272 synthetic anatomy-coupling workcell
This is a **bounded exact source-first continuation**, not a new FEM or biomechanics solver. Original source is public PR74 exact `3502e24b152dfb1fbcfa4482797ce365f2c5a974`; its two Go blobs are used unchanged. Input domain: two rigid bone-like segments, one local-coordinate attachment surrogate, one prescribed-volume prism and independently sized rigid cavity/organ boxes. Mixed-revision and tampered-geometry controls fail closed.

Accepted targets: restore original Go test, source-sha/provenance, one exact rest/posed/resized OBJ+JSON triplet and one source-derived SVG visual with original input SHAs and measured mesh volumes, run under standard public free Ubuntu GHA. Same independent source graph is replayable by human, automation or agent readers, but no 3D human model/organ fitting is implied.

**HELD:** true muscle material law, skin/fat/organ continuum mechanics, strain maps, internal joint geometry registration, organ displacement, contact forces, physiology, clinical accuracy, or source donor rights beyond original synthetic input. Do not transfer protected Oneirifact Foundry/CPE/media to public CI.

DLE: private #167, #242, #245, root #27. Deliver standalone public research receipt; later native generic tissue-layer adapter only after source-admitted donor bakeoff and scientific negative controls.
