# Craniofacial R1 — actual public source-to-consumer contracts

Owner: [private Oneirifact anatomy DLE #242](https://github.com/SemperSupra/oneirifact-private/issues/242#issuecomment-7639925300). This work is separate from ongoing privileged/held FEM, TMJ, public facial reviewer, R12 anatomy UI and protected R009 work. Public standard GHA only; no private CPE, identities, credentials, protected source, payment or release transfer.

Uses `gallery/restore_anatomy_release.py` and `gallery/restore_motion_release.py` in the exact current public source to recover **already admitted reference display releases**, with existing publisher SHA256/identity checks. R1 is not whole-head donor registration or a medical or source-grade biomechanical model. Generated JSON contains derived numeric receipts and exact approved source IDs, not copied mesh binaries.

- A `atlas_contract.mjs`: male 3 and female 4 pinned explicit source identifiers, published atlas/rig inventory and source binary hashes, crosswalk and triangle-index consistency; 10 provenance/units/reflection/identity fail-closed controls per dataset.
- B `skin_transport.mjs`: 12 deterministic source-head-weighted nondegenerate exterior triangles each, 4 source pose controls and independent LBS/barycentric point oracle; 7 negative identity/barycentric/winding/handedness controls each. Comparison threshold 3e-6 m is for Float32 algorithmic agreement only, not physical accuracy. Source-head influence is not a clinical or anatomically segmented face mask.

Run in disposable public CI; tests repeat exactly with deterministic SHA. Outputs are RDT&E candidate receipts, not release gates. Preserve RED and failure logs. Real material, continuum contact, TMJ, registration, tissue interfaces, facial realism and Stable Character CharacterPack remain HELD.
