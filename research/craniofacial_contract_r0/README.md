# Craniofacial source-to-consumer boundary — independent R0 experiments

This is **original synthetic research only**, authorized under [Oneirifact's anatomical DLE #242](https://github.com/SemperSupra/oneirifact-private/issues/242), preregistered in #242 issue comment 7639302687. It does not import private source, person identities, rights-encumbered geometry, or CPE. The Oneirifact typed source authority owns anatomy; Stable Character consumes source-pinned accepted components, not a second anatomy model.

## Falsification-oriented DOE
- **A: source-frame/ontology identity**. A fixed synthetic jaw landmark arrangement with bilateral condyles plus incisor and menton. Original metric anchor oracle, deterministic SHA256 source identity, 2^3 mirror/unit alias/ID-swap DOE and 3 other negative controls. Criteria: 1/8 valid, 7/8 rejects, all negatives rejected; improper reflection never accepted even when RMS to mirrored target = 0. Tolerance 1e-10 m for this exact synthetic fixture, not a biological tolerance.
- **B: local deformed surface binding**. Original 3 cm cheek triangle, barycentric host versus joint-translation proxy in 2^3 compression/shear/opening DOE, six independent negative controls. Criteria: 8/8 local affine anchor error <=1e-12 m, 6/6 invalid rejected, positive oriented area. Not physical volume, pressure, contact, collision or a skin simulation.

TRIZ contradictions: geometric fit versus correct source frame/laterality; cheap rigid host attachment versus deforming surface preservation. Research workcells run on separate public standard Ubuntu jobs with read-only tokens, 7-day synthetic JSON artifacts and repeat-byte checks. No independent review, exact admitted anatomy, native Go/Blender, real mesh, individual identity, WebUI/agent parity or product promotion is claimed.

Run locally (Python 3 stdlib):
```sh
python3 research/craniofacial_contract_r0/frame_contract.py > frame.json
python3 research/craniofacial_contract_r0/surface_binding.py > surface.json
```
