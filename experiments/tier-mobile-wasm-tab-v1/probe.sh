#!/usr/bin/env bash
set -euo pipefail
test -n "$EVIDENCE"; test -n "$CHROME"
tmp="$(mktemp -d)"
xp=""
cleanup() { if [[ -n "$xp" ]]; then kill "$xp" 2>/dev/null || true; wait "$xp" 2>/dev/null || true; fi; rm -rf "$tmp"; }
trap cleanup EXIT
Xvfb -displayfd 3 -screen 0 1024x768x24 -nolisten tcp 3>"$tmp/display" >"$EVIDENCE/xvfb.log" 2>&1 &
xp=$!
for i in {1..100}; do [[ -s "$tmp/display" ]] && break; kill -0 "$xp" || exit 1; sleep .1; done
test -s "$tmp/display"
export DISPLAY=":$(cat "$tmp/display")"
python3 - <<'PY' | tee "$EVIDENCE/xclient.txt"
import ctypes, ctypes.util, os, time
lib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
lib.XOpenDisplay.restype = ctypes.c_void_p
lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
for _ in range(50):
    d = lib.XOpenDisplay(None)
    if d:
        lib.XCloseDisplay(d)
        print("XOpenDisplay PASS", os.environ["DISPLAY"])
        break
    time.sleep(.1)
else:
    raise SystemExit("XOpenDisplay FAIL")
PY
dbus-run-session -- bash -c 'set -e; timeout 3 gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ListNames >/dev/null; echo "session bus PASS"; exec node "$1"' _ "$(dirname "$0")/verify.mjs"
