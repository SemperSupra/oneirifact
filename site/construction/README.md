# Construction Workbench

This public static workbench composes three original construction kits from the
actual source-compiled component products of [public PR 106](https://github.com/SemperSupra/oneirifact/pull/106).
It preserves canonical component pins and offers bounded, editable assembly
recipes. It does not run a replacement solid evaluator in the browser.

## Supported work

- Studded brick bridge: 1–6 courses on each pier; 4- or 6-stud centre spacing.
- Notched beam cabin: 4, 6, 8, 10 or 12 half-height courses; roof height follows.
- Rod and socket frame: positive uniform scale from 0.5 through 2.
- Named part selection by list or 3D click, isolation, assembled/exploded display,
  keyboard camera controls, nominal dimensions, parts list and assembly steps.
- Editable source bundle, saved-request import and assembled GLB export.
- A bounded `window.constructionWorkbench` contract for automation. Local preview
  counters never claim to be canonical native source revisions.

The recipes preserve source semantics. All 25 committed oracle cases were
executed by the native construction CLI. Node tests compare normalized requests,
every pinned source instance, the bill of materials and assembly steps exactly.
The three defaults also match the archived source scenes exactly.

## Geometry and qualification

The browser GLBs come from the existing source-first compiler, OpenSCAD 2021.01
and Blender 5.2.4 LTS on the public runner. These are source-compiled meshes,
distinct from the native voxel mesher. The binary geometry chunk is never edited
by the workbench. It changes instance nodes and display materials only.

Source coordinates use XYZ metres and degrees, applying X, then Y, then Z. glTF
display coordinates use `[x, z, -y]`. Tests compare this basis and quaternion order
against the original producer node transforms, including tilted frame rods.

Mesh edge closure, dimensional fidelity and physical fit are separate claims.
The archived parts passed exact decoded float32 edge-closure checks. The apex hub
contains very small sliver triangles that collapse under a 10 nm diagnostic grid.
Native small-feature sampling, assembly collision, insertion paths, printability,
friction fit and structural loads remain unqualified. The kits are original
research designs, not certified replacements for commercial construction toys.

Explode, isolation and selection are display operations. Source exports always
contain the assembled source placements; GLB exports contain assembled display
meshes with original component definition identities. Scaling an instance does
not regenerate its underlying triangulation.

## Asset custody and reproduction

`gallery/construction-release-lock.json` pins an immutable 19-file asset pack.
`gallery/restore_construction_release.py` validates archive size and digest,
member paths, total expansion, catalog identity and every member digest before
writing the same-origin `site/construction/data` directory.

The first-run `--bootstrap` path reads exactly three public Actions artifacts from
producer run 46159963454. Their immutable artifact IDs and hashes are explicit in
the helpers. `gallery/build_construction_pack.py` reconstructs the pack from those
archives and the minimal, hash-pinned PR 106 source material under
`gallery/construction-sources`. ZIP members use fixed timestamps and stored bytes
to avoid compression-library differences. No private engine source or compiler
Git mapping is included.

The focused `construction-workbench.yml` workflow tests the restored assets using
the existing pinned same-origin model-viewer dependency. Its main-only publication
job creates the missing immutable release after qualification, or verifies the
existing release bytes; it never replaces an existing asset. The normal showcase
workflow restores the same pack and includes the workbench in its Pages artifact.

## Checks

Run after restoring the asset pack:

```sh
node gallery/build_construction_contract.mjs --check
python3 -m unittest discover -s tests -p 'test_construction_pack.py' -v
node --test tests/construction_contract.test.mjs
node tests/smoke_construction.mjs
```

The browser witness requires actual Chromium and the verified model-viewer
runtime under `site/inspect`. It checks actual loaded model nodes against native
oracles, keyboard interaction, selection, isolation, exploded/source separation,
export/import round-trip, rejection controls, mobile layout, rendered pixels and
console/network errors. Screenshots and the machine-readable receipt are retained
as CI artifacts. They are generated UI observations, not synthesized images.

## Pinned viewer runtime policy

The construction page permits WebAssembly execution required by the pinned same-origin model-viewer runtime with the scoped CSP token `wasm-unsafe-eval`. Inline script and JavaScript string evaluation remain blocked; no third-party script or connect origin is added. The actual browser witness proves minimal WASM compilation and rejects JavaScript Function evaluation. Model bytes are fetched only after the user chooses 3D, even though the selected model loads eagerly once requested.
