# Oneirifact all-tier source-free qualification lab

**Scope:** original, stdlib-only Go experiment for the four product editions. This
is **not** the private Oneirifact Foundry, a native mobile/desktop application,
a product entitlement service, a remote job scheduler or a release. No private
code, history, media, third-party CPE, credentials or private artifact is used.
This experiment may be executed on eligible standard public free-tier GitHub
Actions runners because its source and fixtures are original/public-safe.

## Four executable lanes

| Lane | What this experiment actually tests | Not yet proven |
| --- | --- | --- |
| `WEB_FREE` | Pure Go core builds for `js/wasm`; Node executes WASM and the output exactly matches Linux/amd64; source envelope remains exact | Real browser, offline storage, responsive UI, actual Foundry source/CAS and product artifacts |
| `MOBILE_ENHANCED` | `android/arm64` pure-Go build and capability/portability checks, including stylus/missing-feature negatives | Actual Android package/UI/device; iOS build/signing/simulator; touch/power/thermal performance |
| `STUDIO_FULL` | Source-free native execution and tests on public Linux/Windows/macOS runners; cross-target Windows/amd64 and macOS/arm64 compilation | True desktop UI/installer, GPU/Blender integration, actual private Foundry parity and target hardware qualification |
| `COMPUTE_OPTIONAL` | Linux/amd64/arm64 build and explicit per-job, provider, immutable source digest, transfer, cost and unit consent checks; local preference | No remote backend, authentication, lease/cancellation/recovery service, commercial billing or source upload is implemented |

### Shared invariants under test

The portable **study** envelope carries original UTF-8 source bytes in base64
plus a verified SHA-256; it never reserializes its opaque source graph. A lower
capability tier can view unsupported operations read-only and hand off the
**identical** bytes to a higher tier. Unknown schema stays read-only; malformed,
duplicate-key, invalid-size and altered-digest envelopes fail closed. The
`EDIT_CANDIDATE` result explicitly does not grant canonical graph validation,
revision CAS or commit authority. The optional compute tier never becomes a
source authority.

The bounded candidate planner selects an exact operation and a qualified,
*actually probed* provider (fixture booleans are synthetic test assertions),
checks rights, entitlement, features and capacity, prefers admitted local
capacity, and rejects remote use unless an explicit consent scope binds job,
provider, source SHA, operation, source transfer, units and currency/cost.
`SUPPORTED` is a **synthetic plan**, never evidence that a provider ran or
that hardware/entitlements were independently measured.

### Local qualification

```sh
cd experiments/tier-matrix
GOWORK=off GOPROXY=off GOSUMDB=off go test -race -count=2 ./...
GOWORK=off GOPROXY=off GOSUMDB=off go vet ./...
GOWORK=off GOPROXY=off GOSUMDB=off go run ./cmd/tierprobe
```

The public CI additionally runs its original native executable and tests on
standard Linux, Windows and macOS runners, cross-compiles `linux/amd64`,
`linux/arm64`, `windows/amd64`, `darwin/arm64`, `android/arm64`, `js/wasm`, and
executes the WASM via the same Go toolchain's Node runtime. It retains a
versioned, hash-bound artifact receipt. Cross-compilation is **not** a native
app/package or device HIL pass.

## Integration boundaries and next real gates

- **Web:** private DLE #201, stacked bridge drafts #220, #229, #252; actual
  Foundry native/WASM/browser revision + GLB/OBJ/STL parity and rights-admitted
  release before declaring v0.6.0 shipped.
- **Mobile:** private #193/#166; choose the thin native/hybrid shell after a
  measured donor comparison, then Android UI/device and actual iOS toolchain
  build/preview qualification. Transfer portable *accepted* source, not a
  downconverted mesh. No cloud/account obligation for local work.
- **Desktop:** private #166/#201; bind native CLI/API and the common source
  contract into Windows/macOS/Linux studio shells with actual installers,
  keyboard/accessibility, file system and graphics backends; preserve
  no-silent-source-conversion and rights/capability reporting.
- **Compute:** private #236/#191/#201; next evaluate source-revision pinned
  idempotent job manifest, lease/cancel/retry/recovery, local-first provider
  discovery and explicit transfer consent on a bounded authorized execution
  path. Do not provision public stateful infrastructure or incur paid spend.

**DLE authority:** `SemperSupra/oneirifact-private` owner #1, execution #27,
public #201, portability #193, composition #166, trusted transport #191,
long-running operations #236. This experiment is separate from the local
private repository's earlier synthetic `tools/rdte/tiered-delivery-contracts`
and makes no claim to replace its oracles or source approval. Scope must be
reconciled before any common-core integration. Publication of actual private
product source requires an explicit first-party license/file-rights decision.

## R265 original local-first journal

See [LOCAL-JOBS.md](LOCAL-JOBS.md) for the separately qualified source-bound
local filesystem journal, fencing generations, idempotent submit/recovery,
actual Windows/macOS/Linux native execution and Android/WASM compilation.
This is **NOT** a source-authoritative product engine, distributed job server,
or completed mobile/desktop application.
