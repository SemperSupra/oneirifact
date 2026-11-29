#!/usr/bin/env bash
# Compile an original Android SDK shell, without Gradle downloads or private source.
set -euo pipefail
src="$(cd "$(dirname "$0")/.." && pwd)"
output="${1:?Supply a new artifact directory}"
mkdir -p "$output"
sdk="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"
if [[ -z "$sdk" || ! -d "$sdk/platforms" || ! -d "$sdk/build-tools" ]]; then
  echo 'ANDROID_SDK_UNAVAILABLE: no installed SDK platforms/build-tools' >&2; exit 3
fi
mapfile -t platforms < <(find "$sdk/platforms" -mindepth 1 -maxdepth 1 -type d -name 'android-*' | sort -V)
mapfile -t builds < <(find "$sdk/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V)
if (( ${#platforms[@]}==0 || ${#builds[@]}==0 )); then
  echo 'ANDROID_SDK_UNAVAILABLE: no installed platform or build tools' >&2; exit 3
fi
platform="${platforms[${#platforms[@]}-1]}"
tools="${builds[${#builds[@]}-1]}"
android_jar="$platform/android.jar"
for tool in aapt2 d8 zipalign apksigner; do
  if [[ ! -x "$tools/$tool" ]]; then echo "ANDROID_TOOL_MISSING: $tools/$tool" >&2; exit 3; fi
done
if [[ ! -f "$android_jar" ]]; then echo 'ANDROID_PLATFORM_JAR_MISSING' >&2; exit 3; fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/compiled" "$work/generated" "$work/classes" "$work/dex"
"$tools/aapt2" compile --dir "$src/res" -o "$work/compiled"
mapfile -d '' -t res_files < <(find "$work/compiled" -type f -name '*.flat' -print0 | sort -z)
if (( ${#res_files[@]}<3 )); then echo 'ANDROID_RESOURCE_COMPILE_INCOMPLETE' >&2; exit 4; fi
res_args=()
for file in "${res_files[@]}"; do res_args+=(-R "$file"); done
"$tools/aapt2" link -o "$work/unsigned.apk" -I "$android_jar" --manifest "$src/AndroidManifest.xml" \
  --auto-add-overlay --java "$work/generated" "${res_args[@]}"
mapfile -d '' -t java_files < <(find "$src/src" "$work/generated" -type f -name '*.java' -print0)
if (( ${#java_files[@]}<2 )); then echo 'ANDROID_JAVA_SOURCE_INCOMPLETE' >&2; exit 4; fi
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -bootclasspath "$android_jar" \
  -d "$work/classes" "${java_files[@]}"
mapfile -d '' -t class_files < <(find "$work/classes" -type f -name '*.class' -print0)
"$tools/d8" --lib "$android_jar" --min-api 26 --output "$work/dex" "${class_files[@]}"
test -s "$work/dex/classes.dex"
(cd "$work" && zip -q -j unsigned.apk dex/classes.dex)
"$tools/zipalign" -f -p 4 "$work/unsigned.apk" "$work/aligned.apk"
# An ephemeral, untrusted signing key is generated per job. Never ship the key.
keytool -genkeypair -noprompt -keystore "$work/transient.jks" -alias temporary \
  -keyalg RSA -keysize 2048 -validity 1 -storepass android -keypass android \
  -dname 'CN=Untrusted build probe, O=Oneirifact Test, C=US' >/dev/null 2>&1
apk="$output/oneirifact-source-free-debug.apk"
"$tools/apksigner" sign --ks "$work/transient.jks" --ks-key-alias temporary \
  --ks-pass pass:android --key-pass pass:android --out "$apk" "$work/aligned.apk"
"$tools/apksigner" verify --verbose "$apk"
python3 - "$apk" "$output/receipt.json" "$android_jar" "$tools" "$src" <<'PY'
import hashlib,json,pathlib,sys,zipfile
apk,out,platform,buildtools,src=map(pathlib.Path,sys.argv[1:])
with zipfile.ZipFile(apk) as z:
    bad=z.testzip()
    assert bad is None,bad
    names=set(z.namelist())
    assert {'AndroidManifest.xml','classes.dex'}<=names,names
    assert len(z.read('classes.dex'))>100
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report={'schema':'oneirifact.original-android-package/v1',
        'scope':'SIGNED_EPHEMERAL_TEST_APK_NOT_PRODUCT_OR_DEVICE_HIL',
        'package':'org.oneirifact.tierprobe','android_sdk_jar':platform.parent.name,'build_tools':buildtools.name,
        'apk_bytes':apk.stat().st_size,'apk_sha256':h(apk),
        'java_logic_sha256':h(src/'src/org/oneirifact/tierprobe/RawProject.java'),
        'activity_sha256':h(src/'src/org/oneirifact/tierprobe/MainActivity.java'),
        'android_manifest_sha256':h(src/'AndroidManifest.xml'),
        'dex_present':True,'resources_present':True,'signature_verification':'PASS',
        'actual_device':'NOT_RUN','emulator':'NOT_RUN','ios':'NOT_RUN','private_engine':'NOT_INCLUDED',
        'remote_service':'NOT_INCLUDED'}
out.write_text(json.dumps(report,sort_keys=True,indent=2)+'\n',encoding='utf8')
print('ANDROID_ORIGINAL_APK_QUALIFICATION_PASS',report['apk_bytes'],report['apk_sha256'])
PY
