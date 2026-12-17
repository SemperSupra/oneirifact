# Oneirifact

**Dreams Made Digital**

Oneirifact is a procedural 3D creation and exploration project. Its goal is to make editable, reusable designs accessible through a browser and richer local applications.

## Release status

The research workspace connects Body Shape Studio, Motion Studio and Anatomy Explorer. The public landing page is [oneirifact.6502632.xyz](https://oneirifact.6502632.xyz/); the workspace itself is private and access-controlled, so the workbenches are not publicly accessible. This repository is the public source projection, and qualification runs in public CI. They support editable exterior morphology across source modeling ages 1–90, removable source garments, source and generated motion, and partial anatomical references. MotionScore adds semantic movement plans for review. Realistic contact, complete internal anatomy and tissue/cloth mechanics remain unqualified.

The native procedural editor is not yet released. This repository contains the research workspace source, standalone model-generation scripts and delivery checks, not the private procedural engine. Versioned research assets include editable Blender scenes, GLBs, rendered media, source notices and qualification receipts.

Verified releases will include supported features, limitations, build and test instructions, and applicable licensing notices.

## Reproduce the gallery

The gallery contains original standalone procedural studies, not private Oneirifact engine outputs. On a machine with Blender 5.2.4 LTS, run `python3 gallery/build_gallery.py /path/to/blender` from the repository root before serving the site. It produces six actual 720×480 CPU Cycles renders, matching editable Blender scenes, GLB mesh exports, and JSON receipts; verifies model hashes and mesh names and reopens the Blender files. The output directory must not already exist. The public qualification workflow builds and retains the gallery with the qualified site. GLB omits the evaluation ground, lights and cameras; the Blender scene retains them. The two mechanical bearing variants are conceptual assembly studies, not validated engineering designs. No additional license grant is made by these studies.

## Run the project workspace locally

From a fresh checkout, with Python 3.12 or newer and curl, first restore the human assets with the commands below and reproduce the gallery above. Build the static inspector and restore the pinned construction assets before running the checks:

```sh
python3 gallery/build_inspector.py
python3 gallery/restore_construction_release.py
python3 -m unittest discover -s tests -v
python3 -m http.server 8000 --directory site
```

The inspector builder creates `site/inspect`, which must not already exist, and supplies both the gallery's artifact pages and the pinned Model Viewer dependency used by Anatomy Explorer. Construction assets are required by the complete unit-test suite as well as the construction page; their restore command uses the public release pinned in `gallery/construction-release-lock.json`.

Open http://localhost:8000/ in a browser. To exercise a real browser against a disposable local HTTP server, install Chromium or Google Chrome and run `python3 tests/smoke_site.py`. The smoke check exits nonzero if no supported browser is installed.

The public workflow checks the site and real browser navigation on a standard GitHub-hosted Linux runner. After successful qualification on the default branch, the workflow deploys the qualified site to the access-controlled workspace behind the public landing page. No backend, account, or model service is required to run the workspace locally.

## Feedback

Questions are welcome through the [issue tracker](https://github.com/SemperSupra/oneirifact/issues). Please do not include credentials, personal information, or confidential project files.

## Anatomy Explorer

The Anatomy Explorer lives at `anatomy/` in the workspace (run locally as above). The responsive read-only web tier uses the existing local Model Viewer dependency. It includes separate R222 reference layers, R223 female CT registration candidate, R225 pineal recovery, R226 identity and registration receipts, and separate historical female pelvic and grouped CT digit references. The grouped meshes remain unsegmented; they are not individual phalanx reconstructions. The 53 display models span seven datasets, including 16 individually selectable female mammary reference structures. Default image mode avoids a 3D transfer until requested. Browser meshes are explicitly reduced display derivatives where needed; never substitute them for full reference or native editable source. Attribution and source archive digests are carried with the catalog. No medical, complete anatomy or native rig claim.

For an exact display rebuild with Python 3.12+ and curl, run `python3 gallery/restore_anatomy_release.py` (fresh output directory). It retrieves the versioned public release locked by `gallery/anatomy-release-lock.json`, verifies the SHA-256 and every asset before restoring. An offline previously obtained exact pack can be supplied with `--source PATH`. CI uses this same restore path and browser tests; it no longer needs expiring upstream Actions artifacts for the anatomy display corpus. Raw reference generation is separate: `gallery/build_anatomy.py` with the six original pinned inputs and NumPy 2.3.5, trimesh 4.6.8, fast-simplification 0.1.13. No credentials are required by the browser.

## Body Shape Studio

Body Shape Studio edits approximate exterior morphology across **1–90 source modeling years** and **0.45–2.20 m stature**. The two source body families support seven life-stage presets each—**14 female/male preset combinations**—alongside the original adult design path. Eleven regional controls, mass shape, muscularity, torso proportions and spine posture remain editable. The age and mass controls are design parameters, not clinical estimates or growth measurements.

Morphology age, optional chronological age (0–130 years) and functional capability are independent inputs. Chronology and capability do not infer strength, skill or suitable motion. Gender, presentation and the selected anatomical reference configuration are also separate choices. Infancy below one modeling year, prenatal shapes, pediatric organs, puberty and pregnancy anatomy are not produced. Automatic adult-atlas binding is held below morphology age 18; an explicit adult-reference comparison remains separately labeled. Adult internal fit and complete sex-specific system coverage also remain under review. See [life-stage morphology](docs/lifespan-morphology.md).

Saved designs transfer into Motion Studio. Body refits update the original **163-joint rig**, retaining source topology, joint identities and complete skin weights, so existing clips can be mapped onto the revised body. Generated activities are rebuilt against that revised rig. This numerical transport does not establish body-specific balance, contact or technique. Geometry generation runs locally in the browser; original source downloads, images and videos retain their producer appearance.

### Clothing and footwear

The shared editors fit **seven actual source garments** as a separate removable layer. Everyday defaults use T-shirts, trousers and flat shoes; exercise uses activity-appropriate sports clothing, sneakers or bare feet; swimming uses trunks, a one-piece swimsuit or covered T-shirt/shorts combinations. Defaults follow explicit presentation, life stage and activity, with user choices and original source-study appearance available. They do not infer gender or physical ability. Clothing visibility is shared between the editors and can be changed without changing the body, rig, pose, playback clock, camera or anatomical filters. Revised exports include clothing only when it is visible.

These are kinematic source garments with plain display materials. Fit at some deep poses and garment boundaries remains imperfect; adult-authored garments mapped to younger bodies are not child-authored sewing patterns. Cloth/body collision, fabric dynamics and footwear support forces are not simulated. Changing display shoes does not repair an older heel-calibrated source motion. See [garment defaults and limits](docs/wardrobe-defaults.md) and [source garment identity](docs/wardrobe-source-and-fit.md).

Restore the pinned anatomy, original adult basis and motion packs, then compile the pinned life-stage and garment supplements:

```sh
python3 gallery/restore_anatomy_release.py
python3 gallery/restore_adult_design_release.py
python3 gallery/restore_motion_release.py
python3 gallery/build_human_assets.py --cache /tmp/oneirifact-human-source --download
```

Run the release restorers against fresh output directories; they verify the locked archives and assets. The human compiler reuses its verified source cache. Original input hashes, licenses and source identities remain attached to the generated assets.

## Motion Studio

Start with the current generated push-up, swimming or paired activity review. The Activity Lab generates **13 studies** on the selected body and current rig: three support, five swimming and five partner studies. These remain authored kinematic studies; paired translations do not model walking footfalls.

The separately collapsed recorded collection contains **42 products in seven packs, 57 rendered previews, 49 source actor instances and 165 named clip instances with 39 distinct animation names**. It preserves the earlier 30-product collection and adds **12 native studies**: three support, four swimming and five partner approach studies. The native and browser-generated sets have different memberships and evidence; a correction or contact result in one does not qualify the other. Original editable scenes and failing clips remain available. See [the exact catalog contract](gallery/r260-motion-catalog-activation.md) and [R260 delivery scope](docs/r260-delivery-scope.md).

Image mode is the default for source recordings; video and the original GLB load only when requested. The 3D player supports named clips, play/pause, exact time seeking, speed, optional looping, camera orbit and optional camera following. Original root motion is preserved. System and structure filters work during playback and keep anatomy in the shared body frame instead of independently centering or scaling isolated organs. The internal atlas is partial, its derived fitting is approximate, and current kinematic deformation does not establish tissue mechanics.

The original bounded WebGL2 consumer retains all three `JOINTS_n`/`WEIGHTS_n` sets and all nine positive source influences. Qualification compares actual GPU transform-feedback positions against an independent Python double-precision evaluator for every skin and rigid-prop vertex at arbitrary times spanning every named clip, including both actors in paired scenes. Controlled omission of the ninth-influence buffer and corruption of an animated rigid support transform must fail. Actual browser video decoding, mobile layouts, keyboard controls, reduced-motion behavior and no-preload behavior have separate checks. This establishes replay within the measured envelope, not natural movement, contact, physical dynamics, clinical validity or realistic internal deformation. Captured retarget quality remains held. Scene context omitted from each GLB is listed in the interface; the original `.blend` files remain available.

Scientific dispositions remain literal in the browser. The R255 slip study retains `FAIL_DIAGNOSTIC`; the other R255 contact screens retain `HOLD_GEOMETRIC_PROXIMITY_ONLY`. **All 12 new native studies retain contact `FAIL_DIAGNOSTIC`, technique `NOT_ACCEPTED`, realism `HOLD_AUTHORED_KINEMATICS` and physics `NOT_SIMULATED`.** Partner products remain approach studies, and the fist product is a partially curled support study. No completed grip, transferred load or collision-free motion is claimed.

The interface shows recorded target errors, skin height relative to the reference plane, limb and joint observations, fitting offsets and sampled triangle-pair crossings, with original evidence downloadable. Target tracking, surface gaps and physical contact are separate concepts. The original recorded sweep still covers **153 clips and 1,377 poses** from the earlier 30 studies; the 12 native additions use their own exact reports. The live contact inspector evaluates the current exterior body separately, with explicit sampling and search limits. Neither interface measures penetration depth, collision forces or continuous contact safety. The default camera fits all source actors; Frame scene includes wider context without removing vertices. These movements are research studies, not validated exercise or martial-arts instruction.

Restore exact public assets with `python3 gallery/restore_motion_release.py`; it uses versioned release entries, whole ZIP hashes and per-file hashes, with optional `--source` for offline restore. Hosting-platform immutability is not assumed. Rebuild the independent numerical witness with the pinned `tests/motion-reference-requirements.txt`, then run `python3 tests/motion_reference.py site PATH` and `node tests/smoke_motion.mjs PATH`. Extension packs use `gallery/motion-schema.md` and independent release entries. No expiring Actions URL or account is required by the live page.

## MotionScore semantic review

MotionScore R261 presents ten typed scenarios with phrase sequencing, parallel actors, repeats, contact-intent events and expressive styles, with English, German and Thai labels. Scores can be inspected as timelines and downloaded as JSON. They are semantic plans, not new rendered 3D clips, accepted choreography or a physical solver. Existing source recordings and generated Activity Lab motion retain their own qualification. See [the motion-language contract and open work](docs/motion-language-r261.md).

### Body Shape export state and appearance

Use `getExportState().canExport` to check whether the current draft has a successful build. The draft and applied counters are local to one controller instance. They reset on reload and cannot identify a saved design or a revision across sessions. A new file selection supersedes pending reads, even when the new file is invalid. Editing while a read is pending keeps the edit.

The guide, Motion help and human status pages load shared appearance JavaScript. Their static content remains readable without that enhancement.
