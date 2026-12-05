#!/usr/bin/env bash
set -euo pipefail
out="${EVIDENCE:?}"; mkdir -p "$out"
chrome="${CHROME:?}"
probe() {
  local name="$1"; shift
  local d="$out/$name" profile pid port="" status="NO_PORT" early="running" exitcode
  mkdir -p "$d"; profile=$(mktemp -d)
  printf 'DISPLAY=%s\n' "${DISPLAY:-unset}" >"$d/environment.txt"
  if [[ -n "${DISPLAY:-}" ]]; then xdpyinfo -display "$DISPLAY" >"$d/display.txt" 2>&1 || true; fi
  printf '%q ' "$chrome" "$@" --no-sandbox --disable-dev-shm-usage --remote-debugging-port=0 "--user-data-dir=$profile" --window-size=1024,768 about:blank >"$d/command.txt"
  "$chrome" "$@" --no-sandbox --disable-dev-shm-usage --remote-debugging-port=0 "--user-data-dir=$profile" --window-size=1024,768 about:blank >"$d/stdout.log" 2>"$d/stderr.log" &
  pid=$!
  for ((i=0;i<100;i++)); do
    if [[ -s "$profile/DevToolsActivePort" ]]; then port=$(head -n1 "$profile/DevToolsActivePort"); cp "$profile/DevToolsActivePort" "$d/DevToolsActivePort"; break; fi
    if ! kill -0 "$pid" 2>/dev/null; then early="exited"; break; fi
    sleep .1
  done
  if [[ "$port" =~ ^[0-9]+$ ]]; then
    for ((i=0;i<20;i++)); do
      if curl -fsS --max-time 2 "http://127.0.0.1:$port/json/version" >"$d/version.json" 2>>"$d/curl.log" && python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); assert j["webSocketDebuggerUrl"].startswith("ws://127.0.0.1:"); assert j["Browser"]' "$d/version.json"; then status="DEVTOOLS_OK"; break; fi
      sleep .1
    done
    [[ "$status" == DEVTOOLS_OK ]] || status="PORT_NO_ENDPOINT"
  fi
  if kill -0 "$pid" 2>/dev/null; then kill "$pid" 2>/dev/null || true; fi
  set +e; wait "$pid"; exitcode=$?; set -e
  printf '%s\t%s\t%s\t%s\n' "$name" "$status" "$early" "$exitcode" | tee -a "$out/cells.tsv"
  rm -rf "$profile"
}
if [[ "${1:-}" == wrapped ]]; then probe wrapped-headed; exit 0; fi
printf 'name\tstartup\tprecleanup\texit\n' >"$out/cells.tsv"
probe headless --headless
# Reproduce the prior workflow's wrapper separately and preserve wrapper stderr.
set +e
xvfb-run -a -e "$out/xvfb-wrapper.log" bash "$0" wrapped >"$out/wrapped.log" 2>&1
wrapper_rc=$?
set -e
printf 'wrapper_exit=%s\n' "$wrapper_rc" >>"$out/wrapped.log"
# Explicit isolated display, no fixed number or competing server.
Xvfb -displayfd 3 -screen 0 1024x768x24 -nolisten tcp 3>"$out/display-number.txt" >"$out/xvfb-explicit.log" 2>&1 &
xp=$!; trap 'kill "$xp" 2>/dev/null || true' EXIT
for ((i=0;i<50;i++)); do [[ -s "$out/display-number.txt" ]] && break; kill -0 "$xp" 2>/dev/null || break; sleep .1; done
if [[ -s "$out/display-number.txt" ]]; then
  export DISPLAY=":$(cat "$out/display-number.txt")"
  for ((i=0;i<30;i++)); do xdpyinfo -display "$DISPLAY" >"$out/display-health.txt" 2>&1 && break; sleep .1; done
  probe explicit-headed
  probe explicit-headed-no-gpu --disable-gpu
else
  printf 'explicit-headed\tNOT_RUN_DISPLAY\tunknown\tNA\nexplicit-headed-no-gpu\tNOT_RUN_DISPLAY\tunknown\tNA\n' >>"$out/cells.tsv"
fi
cat "$out/cells.tsv"
# Diagnostic success = measured all four cells and valid headless control, not product PASS.
awk -F '\t' 'NR>1 {n++; if($1=="headless" && $2=="DEVTOOLS_OK") b=1; if($2 ~ /^NOT_RUN/) bad=1} END{exit !(n==4 && b && !bad)}' "$out/cells.tsv"
