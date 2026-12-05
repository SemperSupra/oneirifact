#!/usr/bin/env bash
set -euo pipefail
test -n "$EVIDENCE"; test -n "$CHROME"
mkdir -p "$EVIDENCE"
out="$(realpath "$EVIDENCE")"
tmp="$(mktemp -d)"
xp=""
cleanup() { if [[ -n "$xp" ]]; then kill "$xp" 2>/dev/null || true; wait "$xp" 2>/dev/null || true; fi; rm -rf "$tmp"; }
trap cleanup EXIT
Xvfb -displayfd 3 -screen 0 1024x768x24 -nolisten tcp 3>"$tmp/display" >"$out/xvfb.log" 2>&1 &
xp=$!
for i in {1..100}; do [[ -s "$tmp/display" ]] && break; kill -0 "$xp" || exit 1; sleep .1; done
test -s "$tmp/display"
export DISPLAY=":$(cat "$tmp/display")"
python3 - <<'PY' | tee "$out/xclient.txt"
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
cat > "$tmp/cell.sh" <<'CELL'
#!/usr/bin/env bash
set -euo pipefail
name="$1"; shift
p="$TMP_ROOT/$name"; mkdir -p "$p"
bus=unavailable
if command -v gdbus >/dev/null; then
  if timeout 3 gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ListNames >/dev/null 2>&1; then bus=connected; else bus=not_connected; fi
fi
printf 'bus=%s\n' "$bus" > "$EVIDENCE/$name.bus"
start=$(date +%s%3N)
"$CHROME" --no-sandbox --disable-dev-shm-usage --no-first-run --no-default-browser-check --remote-debugging-address=127.0.0.1 --remote-debugging-port=0 --user-data-dir="$p" --window-size=1024,768 "$@" about:blank >"$EVIDENCE/$name.stdout" 2>"$EVIDENCE/$name.stderr" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
result=NO_ENDPOINT
deadline=$((start+30000))
while (( $(date +%s%3N) < deadline )); do
  if ! kill -0 "$pid" 2>/dev/null; then result=EARLY_EXIT; break; fi
  if [[ -s "$p/DevToolsActivePort" ]]; then
    read -r port < "$p/DevToolsActivePort"
    if [[ "$port" =~ ^[0-9]+$ ]] && curl --noproxy '*' -fsS --max-time 1 "http://127.0.0.1:$port/json/version" >"$EVIDENCE/$name.endpoint.json" 2>/dev/null && python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["Browser"] and d["webSocketDebuggerUrl"].startswith("ws://127.0.0.1:")' "$EVIDENCE/$name.endpoint.json"; then result=DEVTOOLS_OK; break; fi
  fi
  sleep .2
done
elapsed=$(($(date +%s%3N)-start))
alive=no; if kill -0 "$pid" 2>/dev/null; then alive=yes; kill "$pid" 2>/dev/null || true; fi
for i in {1..25}; do kill -0 "$pid" 2>/dev/null || break; sleep .2; done
kill -KILL "$pid" 2>/dev/null || true
set +e; wait "$pid"; rc=$?; set -e
trap - EXIT
printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$result" "$elapsed" "$bus" "$alive" "$rc" | tee -a "$EVIDENCE/cells.tsv"
CELL
export TMP_ROOT="$tmp" EVIDENCE="$out" CHROME
printf 'cell\tresult\telapsed_ms\tbus\talive_before_cleanup\texit_after_cleanup\n' > "$out/cells.tsv"
bash "$tmp/cell.sh" headless --headless
bash "$tmp/cell.sh" headed_inherited
command -v dbus-run-session
dbus-run-session -- bash "$tmp/cell.sh" headed_clean_bus
test "$(wc -l < "$out/cells.tsv")" -eq 4
grep -q $'^headless\tDEVTOOLS_OK\t' "$out/cells.tsv"
grep -q '^bus=connected$' "$out/headed_clean_bus.bus"
