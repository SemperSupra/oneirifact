#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:?Provide output directory}"
mkdir -p "$out"
sdk="$(xcrun --sdk iphonesimulator --show-sdk-path)"
test -d "$sdk"
mkdir -p "$out/OneirifactTierProbe.app"
xcrun swiftc -swift-version 5 -parse-as-library \
  -sdk "$sdk" -target arm64-apple-ios17.0-simulator \
  "$src/Sources/PortableProject.swift" "$src/Sources/OneirifactApp.swift" \
  -o "$out/OneirifactTierProbe.app/OneirifactTierProbe"
cp "$src/Resources/Info.plist" "$out/OneirifactTierProbe.app/Info.plist"
for lang in en de th; do
  mkdir -p "$out/OneirifactTierProbe.app/$lang.lproj"
  cp "$src/Resources/$lang.lproj/Localizable.strings" "$out/OneirifactTierProbe.app/$lang.lproj/Localizable.strings"
done
plutil -lint "$out/OneirifactTierProbe.app/Info.plist"
codesign --force --sign - "$out/OneirifactTierProbe.app"
codesign --verify --strict "$out/OneirifactTierProbe.app"
python3 - "$out" "$sdk" <<'PYRECEIPT'
import hashlib,json,pathlib,sys
out,sdk=map(pathlib.Path,sys.argv[1:])
app=out/'OneirifactTierProbe.app'
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files={str(p.relative_to(app)):{'bytes':p.stat().st_size,'sha256':h(p)} for p in sorted(app.rglob('*')) if p.is_file()}
assert {'OneirifactTierProbe','Info.plist','de.lproj/Localizable.strings','th.lproj/Localizable.strings','en.lproj/Localizable.strings'} <= set(files)
report={'schema':'oneirifact.original-ios-shell/v1','scope':'SOURCE_FREE_SIMULATOR_BUILD_NOT_DEVICE_HIL',
        'target':'arm64-apple-ios17.0-simulator','sdk':sdk.name,'bundle':'org.oneirifact.tierprobe',
        'files':files,'ad_hoc_codesign':'PASS','actual_simulator_launch':'NOT_RUN','physical_iphone':'NOT_RUN',
        'actual_private_foundry':'NOT_INCLUDED','network_service':'NOT_INCLUDED','store_distribution':'NOT_RUN'}
(out/'receipt.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
print('R267_IOS_SIMULATOR_BUNDLE_BUILT',len(files))
PYRECEIPT
