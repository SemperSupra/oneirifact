#!/usr/bin/env bash
set -euo pipefail
out="$1"
here="$(cd "$(dirname "$0")" && pwd)"
donor="$here/../tier-interactive-web-v1"
mkdir -p "$out/extension/editor" "$out/extension/workflow-catalog" "$out/workspace"
cp "$here/package.json" "$here/extension.js" "$out/extension/"
cp "$here/README.md" "$out/extension/readme.md"
cp "$here/host-editor.js" "$out/extension/editor/"
cp "$here"/workflow-catalog/* "$out/extension/workflow-catalog/"
printf '%s' '{"revision":0,"x":20}' > "$out/workspace/demo.oi-fixture"
python3 - "$donor/index.html" "$out/extension/editor" <<'PY'
import sys,pathlib
src=pathlib.Path(sys.argv[1]).read_text()
dst=pathlib.Path(sys.argv[2])
css=src.split('<style>',1)[1].split('</style>',1)[0]
markup=src.split('</style>',1)[1].split('<script',1)[0]
(dst/'style.css').write_text(css+'\nbody{color:var(--vscode-editor-foreground);background:var(--vscode-editor-background);margin:1rem auto}button,input{color:var(--vscode-button-foreground);background:var(--vscode-button-background);border:1px solid var(--vscode-contrastBorder,transparent)} pre{white-space:pre-wrap;overflow-wrap:anywhere}\n')
(dst/'index.html').write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="CSP_TOKEN"><meta name="wasm-uri" content="WASM_URI"><link rel="stylesheet" href="STYLE_URI"></head><body>'+markup+'<script src="GO_URI"></script><script src="SCRIPT_URI"></script></body></html>')
PY
(cd "$donor"; export GO111MODULE=off GOPROXY=off GOSUMDB=off GOWORK=off; go vet model.go model_test.go; go test -race -v model.go model_test.go; GOOS=js GOARCH=wasm go build -o "$out/extension/editor/editor.wasm" model.go main_js.go)
cp "$(go env GOROOT)/misc/wasm/wasm_exec.js" "$out/extension/editor/"
(cd "$out/extension"; find . -type f -print0 | sort -z | xargs -0 sha256sum > "$out/package-files.sha256")
