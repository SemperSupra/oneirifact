# R266 — Original Android sandbox and source-file shell

This experiment is deliberately original, public-safe and dependency-free beyond
an installed Android SDK, JDK, Python 3 and the standard Android build tools.
It is **not** an accepted Oneirifact native app release, private Foundry
integration, signed store product or Android device qualification.

## What is actually implemented

- An actual Android `Activity` with EN/DE/TH localized labels and accessible
  platform-native buttons for **Open raw project** and **Export unchanged source**.
- A system document picker for explicit source import/export, no INTERNET
  permission or automatic network transfer, and private app-sandbox storage to
  survive ordinary application restart. Export is always an explicit action.
- Bounded raw UTF-8 byte import (128 KiB), SHA-256 display, fail-closed invalid
  UTF-8, no implicit graph JSON parse or source down-conversion. Files remain
  **UNVERIFIED** because this probe has no Go Foundry graph/CAS authority.
- A non-Android Java acceptance fixture proves exact UTF-8 byte preservation,
  digest generation, duplicate-key retention for later authoritative validation,
  rejection of empty/invalid/oversized inputs, and the boundary-size positive.
- An installed Android SDK/build-tools build via AAPT2, javac, d8, zipalign and
  apksigner. It outputs an actual APK signed by an **ephemeral untrusted testing
  key** that is never uploaded. `apksigner verify` and ZIP member integrity are
  the admission checks. The package is not a production signing/distribution.

## Reproduce on an authorized Android SDK host

```bash
python3 scripts/verify-source.py
javac --release 8 -encoding UTF-8 -d /tmp/r266-java \
  src/org/oneirifact/tierprobe/RawProject.java tests/RawProjectTest.java
java -cp /tmp/r266-java RawProjectTest
bash scripts/build-android.sh /tmp/r266-package
```

The public GitHub workflow `qualify-tier-android.yml` performs those steps on
an ordinary `ubuntu-24.04` runner and retains the exact APK and receipt. It is
not deployed to GitHub Pages, a device, a simulator, or an app store.

## Next platform gates

- **Android:** installed APK boot on a real emulator/device, activity pause and
  process restart, document-picker import/export hash equivalence, portrait /
  landscape / large text / TalkBack / touch targets / storage denial and quota.
- **iOS:** independently compile and evaluate an original, capability-equivalent
  Swift/iOS simulator shell on authorized Mac/Xcode; do not treat Android or
  macOS builds as iOS simulator qualification.
- **Portable user project:** bind import to the *actual admitted* canonical
  Go graph schema and revision/CAS, preserving unknown ops read-only and
  rejecting ambiguous source. This sample deliberately does not edit a graph.
- **Full tier delivery:** entitlement, product license, source rights, signing,
  installation, native integration, and commercial distribution need their own
  independent review. No CPE, paid compute, secret or private checkout used.

The public experiment has no dependencies on the private Go product repository
or current WebUI layout and is a parallel workcell under private #193/#27.
