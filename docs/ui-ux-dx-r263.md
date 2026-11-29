# R263 — Adaptive UI/UX/DX review and capability boundaries

Status: **candidate public review**, not the accepted deployed release. Public main baseline: `c220a1455aa9196e70f080e15d36aa60270cabb1`. Motion-specific adaptive layout lives in separate draft PR #134. Additional homepage/anatomy/construction/human-shell improvements live in this independent branch. Both require real browser and existing source/evidence gates.

## Audiences and current reality

| Audience | Existing concrete path | Deficiency | Acceptance requirement |
| --- | --- | --- | --- |
| Human (creative explorer) | Home, Morphology, Motion, Anatomy, Construction; source videos, current full-weight WebGL, generated GLB and JSON | Motion controls force page scrolling away from the viewer; pages have unrelated widths, huge introductory blocks and limited keyboard-aware workspaces | Use source-aware desktop panes, ordered compact mobile journey, touch, keyboard, zoom, readable dark/light/system themes and provenance access |
| Automation (scripted repeatable tasks) | Motion `window.motionStudio`; Body `window.bodyShapeStudio`; Construction `window.constructionWorkbench`; MotionScore `window.oneirifactMotionLanguage` | APIs are inconsistent, some mutable/undocumented and browser-scoped; Anatomy is UI-driven; no common transport, authorization or idempotent shared state | Typed operation envelopes, deterministic output, strict validation, stable revision/selection identity, browser/CLI/API equivalence once a core actually exists |
| Agent (delegated, self-verifying work) | Public source + deterministic recipes, construction request schema, artifacts, logs and immutable source receipts | No public MCP/agent service, capability discovery, shared revision lease, tool audit log or actor authorization model | Machine-readable capability catalog, bounded tool specifications, expectedRevision/idempotency, immutable task receipts, attribution and fail-closed ACL; **do not represent browser globals as MCP** |

The current public machine-readable admission inventory is `site/ux-capabilities.json`. It distinguishes actual browser functions from absent native, CLI, API and MCP tiers. Human interfaces should present only supported actions, and an agent must receive the same truthful capability restrictions.

## Primary web problem, observed in code

- `site/motion/motion.css`: `main`, topbar and footer cap at 1440px, studio uses one stage column plus 280px clip column, canvas 4:3 max 660px.
- `site/motion/index.html`: full 3D stage first, then five increasingly dense editors in a single vertical stack—Activity/Contact, MotionScore, Morphology, Anatomy and Hands/Face. The working model scrolls off-screen before controls are reached. Important status/provenance is separated from controls.
- `site/index.html`: 56rem article-like layout, one card per large vertical section.
- `site/anatomy/viewer.css` plus shared human stylesheet: up to 88rem and a two-pane explorer; the inventory scrolls but the large display is underused.
- `site/construction/construction.css`: already a 3-column workbench and a relatively strong browser JS request/revision core; bounded at 1560px, stage 440/510px on large displays. Existing responsive rules flatten at small widths.
- `site/morph` is restored from a **pinned release**. Its source bytes/hashes cannot be silently edited just to change layout. The overlay in the shared, source-owned human stylesheet removes a wide-screen cap without republishing or mutating that pinned product. Further source DOM-specific improvements require its own visual evidence and authorization.

## Target viewport matrix (CSS pixels)

| Effective viewport | Intended public layout | Tests required |
| --- | --- | --- |
| 320×720 (400% of 1280 CSS px) | No two-dimensional document scrolling, direct access to all tools; native tables/canvas may scroll internally where meaningful | WCAG 2.2 1.4.10 reflow, keyboard/zoom and focus reachability |
| 390×844 mobile | Viewer first, horizontally browsable clips, selectable controls, deliberate lazy 3D load | Touch targets, scroll, keyboard, non-WebGL graceful fallback |
| 820×1180 tablet | Compact / sequential controls; no hidden features | Orientation, pane order, media resizing |
| 1366×768 laptop | Viewer and inspector side-by-side, clip selector accessible in second row | Source/clock/3D camera stable across edits |
| 2560×1440 DPR2 desktop | Source navigation, sticky live viewer and bounded inspector columns together | Widescreen utilization, independent inspector scroll, screenshots, focus mode, pixel-budget gate |
| 3840×2160 with OS/OS-browser scaling | Pick layout from **CSS viewport**, not raw physical resolution; cap frame buffer cost | DPR/video/GPU bounds, application responsiveness and no lost source state |

The R263 Motion patch chooses expanded at width ≥1500 and height ≥680 CSS px, medium at width ≥1050 and height ≥640, otherwise compact. These are tunable *layout parameters*, not product entitlement tests. The WebGL canvas remains on-demand and pixel-budgeted. Do not interpret a wide monitor as native desktop-app access, nor a mobile-sized window as native iOS/Android support.

## Tiered product plan (do not overclaim)

1. **Browser PWA/SPA research tier — current.** Browser-local interactive source viewing and bounded authoring/extraction, deployment as static public assets; no account, server or paid feature needed for these demos. WebGL2 is the deployed 3D path; optional capabilities must be probed and disclosed before offering them.
2. **Enhanced mobile tier — planned, not published.** OS-native file integration, device-appropriate gestures, controlled background operations, battery/memory controls, optional synchronized worksets and mobile platform UI. Different runtime does not mean a lower-fidelity underlying artifact or incompatible serialization.
3. **Full desktop tier — planned, not published.** High-DPI workspaces, multiwindow/docking, GPU capabilities where available, native file systems, local model/backends and larger scene complexity.
4. **Optional long-running backend — planned and demand-driven.** Rendering, baking, simulating, large inverse search, heavy provenance/audit. Use it only when local capability or budget warrant it, with explicit cost/authorization/continuation state.

All three audiences need the same **Durable, Legible, Executable** source-of-truth model. Proposed core state machine: `UNLOADED → LOADING → READY → DIRTY → VALIDATING → EVALUATING → READY` or explicit `FAILED/SUPERSEDED/CANCELLED` with immutable receipts. The route to this is through versioned atomic commands, expected revisions, idempotency keys, deterministic output artifacts and event subscriptions, with thin GUI/CLI/API/MCP adapters. The current public demo does **not** implement this end-to-end across products; especially no agent identity, authorization or remote service operation should be simulated by UI-only JavaScript.

## Acceptance and evidence

- Source-bound screenshot matrix for Home, Anatomy, Morph and Construction; actual responsive Motion Studio test separately in PR #134.
- No loss of original models, camera/clock/selection, all source weights, removable clothing controls, anatomy filters, downloads, proofs, failure counters or native catalog hashes.
- Confirm focus and keyboard semantics against [WAI-ARIA Tabs Pattern](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/), zoom/reflow against [WCAG 2.2 1.4.10](https://www.w3.org/TR/WCAG22/#reflow), adaptive window behavior against [Apple HIG Layout](https://developer.apple.com/design/human-interface-guidelines/layout), and high-DPI canvas budget against [MDN Canvas optimization](https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API/Tutorial/Optimizing_canvas).
- English, German and Thai content/localization remains a **separate** functional qualification requirement. An EN/DE/TH label selector in MotionScore alone is not complete interface localization.
- Current and planned motion physics, body/organ accuracy, anatomical contact, force simulation, and wrist/tissue corrections remain independent **HELD** investigations. UI polish may not upgrade their status.
- Visual artifacts not in Git must be saved to owner-controlled Drive with SHA/size/readback, preserving old screenshots and negative fixtures.

## Integration order

The independent public R263 Motion PR #134 and cross-surface UI PR should finish individual free-public-Action tests. Reconcile both against latest accepted main (including any R260 native and R262 source work) before merges and production. Deploy only a fully reviewed merged tree, verify the exact live manifest, and preserve PR/head/run/screenshots in DLE. Stop on contact/physics overclaim, malformed generated HTML, failed screenshot/window reflow, missing source rights or unknown external-service expenses.
