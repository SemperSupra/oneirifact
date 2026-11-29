# R265 — Bounded, source-bound local job journal across tiers

**Status:** public-safe, original-source Go experiment; NOT a production Oneirifact service,
remote compute backend, authenticated authority, Android application, or desktop installer.
No private Foundry graph, private source/history, proprietary assets, CPE or credentials.

This packet advances the **same** `tiermatrix` source-free module used by the R264
four-tier portability and capability study. It does not create a second graph
editor or new source semantics.

## Executable behavior

- An admitted *synthetic* policy decision and exact SHA-256 of raw UTF-8 input
  are required to queue a job. Source is stored as an immutable, length-bounded,
  digest-named local object; unexpected source, wrong rights/entitlement,
  missing capabilities and remote-only candidate inputs reject without a job.
- Accepted operations move `QUEUED → RUNNING → COMPLETE`, or `QUEUED/RUNNING
  → CANCELLED`. An expired `RUNNING` lease may be re-claimed with a monotonically
  increasing generation. The old worker generation cannot publish a result.
- Completion stores the actual output as a digest-named object; restart reads
  the same committed source/result bytes. Identical submit/finish/cancel replays
  are idempotent; a conflicting job ID or mismatched completion fails closed.
- A bounded immutable JSON snapshot is written for each accepted transition.
  Each snapshot is lexically strict, versioned, SHA-256 sealed and chained to
  the preceding snapshot. Temporary incomplete files do not commit. A missing,
  corrupt or reordered snapshot, unknown field, modified content, or invalid
  object rejects recovery. Hard-link publication prevents two simultaneous
  openers from silently overwriting the same numbered revision.
- The Linux, Windows and macOS public standard runners execute real filesystem
  submission, lease re-claim, stale-token rejection, output readback and process
  *reopen*. Android ARM64 and `js/wasm` compilation is a check, not an installed
  mobile app or a browser storage test.

Run locally from `experiments/tier-matrix`:

```sh
GOWORK=off GOPROXY=off GOSUMDB=off go test -race -count=3 ./...
GOWORK=off GOPROXY=off GOSUMDB=off go vet ./...
GOWORK=off GOPROXY=off GOSUMDB=off go run ./cmd/tiersession
```

The CLI prints a deterministic source-bound receipt with `SYNTHETIC_SINGLE_PROCESS_ONLY_NOT_PRODUCT_OR_REMOTE`.
The new workflow `qualify-tier-local-jobs.yml` runs on public `ubuntu-24.04`,
`windows-2025`, and `macos-15`, with additional cross-target build checks.
Every CI step is read-only, without deployment, credentials or protected source.

## Deliberate limits and remaining integration

This is a **single-process** journal with a failure-detecting no-overwrite
publication rule; competing processes are NOT coordinated as a distributed
scheduler and must reopen on conflict. It is not a lock manager or full
cross-process CAS. Directory durability across all OS/filesystems, interrupted
power-loss recovery, disk quota/permission failures, encrypted storage,
authentication, trusted clocks, untrusted multiuser access and a full repair
procedure are not proven. The SHA hash detects ordinary corruption but is not
an authenticated signature against deliberate history rewriting. Logical ticks
are injected and NOT independently trusted wall-clock or leased host authority.

There is **no remote connection**, source transfer, sandboxed real worker,
billing, real job execution or commercial hosted service. The `Request.Entitled`,
`Request.Rights`, `Candidate.Qualified` and `Candidate.Probed` flags remain
fixture-supplied synthetic assertions, not an identity/authorization service.

Next integration tasks:

- **Web:** keep actual private `#220/#229/#252` native/WASM/browser CAS parity
  and CPE-free v0.6 product release gates separate; no browser LocalLedger
  storage is claimed.
- **Mobile:** qualify native Android application lifecycle, sandbox storage,
  touch and actual device/emulator; use the portable envelope unchanged. This
  source-free cross-build is not an APK or iOS target.
- **Desktop:** bind the accepted native Foundry graph and live project storage
  to an actual Windows/macOS/Linux studio app with OS filesystem and GUI HIL;
  this journal is a separately qualified reference for safe local snapshots.
- **Compute:** reimplement/bridge through authorized `#236` durable LRO
  control-plane and `#191` security policy before any real trusted runner or
  remote use. The new local contract is a critic/evidence donor, not production.

Source rights, owner release license, and CPE policy remain unchanged. The
public R264/R265 programs are original admitted synthetic studies, not
publication grants for the private product.

## R265 bounded local acceptance (before hosted CI)

The original source was executed on local Go 1.23.2/linux-amd64 using
`go test -race -count=3 ./...`, `go vet ./...`, actual CLI journal reopen,
Android/arm64 pure-Go compile and js/wasm compile; all these checks passed.
The deterministic native receipt SHA-256 is
`ec1d6462fb118147ede6441a89c0c82ed5e81ee3d16e8cb9a1fd3d3f97d594cd`.
This is a local test receipt and **does not** substitute for the separate
Windows/macOS/Linux hosted acceptance or actual mobile/backend hardware tests.
