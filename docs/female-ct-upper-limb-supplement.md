# Additional female CT arm references

R259 makes six existing, named female CT source meshes available to the motion
viewer: left/right humerus, radius and ulna. These are optional reference bones
with their own provenance. They do not replace the HRA atlas, and they do not
make the female anatomical system complete.

## Source identity and selection

The source is the [BoneHub Visible Human CT dataset](https://huggingface.co/datasets/BoneHub/visible-human-3d-models)
at publisher revision `9cdfccfc74a42ea657c2adf055513e6371239f49`, under CC BY 4.0.
Credit Seyed Hamidreza Alavi and Malte Asseln, DOI
[10.57967/hf/10464](https://doi.org/10.57967/hf/10464), and the underlying aligned
CT release by Andreassen et al., DOI
[10.1038/s41597-022-01905-2](https://doi.org/10.1038/s41597-022-01905-2).
The [original R222 acquisition](https://github.com/SemperSupra/oneirifact/actions/runs/46086684185)
records that same publisher revision.

The optional layer reads the already admitted, reduced browser asset
`ct-regional.glb` from `anatomy-display-r257-v4`, SHA256
`bdc27ee603d1925744d1ce5268070a549f89ec44f0b58036f481831a713060a1`.
No additional binary asset is needed. The manifest verifies every selected
part's decoded vertex coordinates and local triangle indices. R259 preserves
all **4,551 vertices and 9,078 triangles** of these six display parts; it does
not restore the higher-resolution upstream STL surfaces.

| Source ID | Structure | Target source-rig segment |
|---|---|---|
| `bone_134_HUMERUS_LEFT` | Left humerus | `upperarm01.L` → `lowerarm01.L` |
| `bone_135_RADIUS_LEFT` | Left radius | `lowerarm01.L` → `wrist.L` |
| `bone_137_ULNA_LEFT` | Left ulna | `lowerarm01.L` → `wrist.L` |
| `bone_139_HUMERUS_RIGHT` | Right humerus | `upperarm01.R` → `lowerarm01.R` |
| `bone_140_RADIUS_RIGHT` | Right radius | `lowerarm01.R` → `wrist.R` |
| `bone_142_ULNA_RIGHT` | Right ulna | `lowerarm01.R` → `wrist.R` |

The motion census retains **948 HRA adult source elements** and reports the
**six additional CT meshes separately**. Their combined display census is 954
source elements, not 954 complete organs or individual bones. An explicit
`female_reference` configuration is required. Appearance and gender labels do
not select or replace anatomy.

## Registration and morphology

Each upper arm uses a proper uniform similarity transform. The radius and ulna
on each side share one forearm transform, which preserves their source spatial
relationship. Independently centering both bones on the forearm axis would
collapse their relative offset; this implementation does not do that.

The source endpoints are means of vertices in the extreme 10% of the principal
axis. Source roll uses the projected radius-minus-ulna centroid direction.
Target endpoints come from the actual inverse-bind rest joints, and target
roll uses the thumb and little-finger roots. The manifest retains all endcap
vertex witnesses. These are **geometric fitting proxies**, not accepted
anatomical joint centers or axes.

Every morphology change rebinds from the unchanged CT reference to the newly
refitted rest rig. The current animation frame and selected filters never
enter registration. Each original bone then follows one rigid source joint.
The source rig, source animation, original HRA placement and original CT
geometry remain unchanged. Forearm pronation/supination, articular contact and
bone-to-skin containment are not qualified.

## Known right-ulna source gap

The right-ulna source has a substantially shorter extent. This is already
present in the original publisher STL at the same immutable revision used by
R222; it was not introduced by the R259 binding. Independent source readback
measured principal-axis mesh spans of **0.236002545 m left** and
**0.150879662 m right**, a right/left ratio of **0.639313708**. The frozen browser
display has a ratio of **0.635365557** after the prior registration/decimation.
These are source-mesh diagnostics, not accepted anatomical bone lengths.

The original STL SHA256 values are
`f1ad7953a1e693d6a275bbf31b24cc7087085435d64de87edd4b336daffd09ae` (left)
and `291810ccbc225e3264a8fc91ec024784b29750297a3707a02063f23a90e7ffda`
(right). The source gap remains visible and no proximal geometry is invented.
The additional layer therefore defaults off and retains
`HOLD_ANATOMICAL_SURFACE_FIT`.

## Qualification and use

`tests/test_female_skeleton_supplement.mjs` uses the actual restored source and
motion products. At 1.45 m, 1.70 m and 2.00 m, it checks 180 pose samples across
12 clips, explicit 45°/90°/120° elbow overrides, and a separate paired actor.
It independently checks proper rotations, uniform source-edge scaling,
registered endcap vertex means, palette transport, immutable source data,
unchanged HRA placement, separate censuses and actor isolation. Corrupt source
bytes, corrupt manifest bytes, unverified source objects, duplicate additions,
unsupported configurations and invalid skins are rejected.

The observed maximum moving fitted-endpoint residual is below **0.000153 mm**;
the maximum independent per-vertex transport difference is below
**0.000146 mm**. Actual registered endcap-vertex means reproduce the fitted rest
proxies within **0.00000524 mm**. These results qualify source transport and the
declared fitting construction. They do not validate anatomical surface fit.

```sh
python3 gallery/restore_anatomy_release.py
python3 gallery/restore_adult_design_release.py
python3 gallery/restore_motion_release.py
node tests/test_female_skeleton_supplement.mjs site /tmp/female-ct-evidence
```

Reproduce the manifest with
`python3 gallery/build_female_upper_limb_manifest.py site/anatomy/data/ct-regional.glb /tmp/female-upper-limb-source.json`.
Its exact SHA256 is pinned in `site/human/female-skeleton-supplement.js`.

The API loads with `loadFemaleUpperLimbReference()`, binds with
`bindFemaleUpperLimbSupplement(model, reference, options)`, and combines one
actor with `appendFemaleUpperLimbSupplement(atlasBinding, supplementBinding)`.
All matrices and source pins are included in `receipt.supplemental_sources`.
