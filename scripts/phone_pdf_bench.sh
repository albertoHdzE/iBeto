#!/usr/bin/env bash
# PDF-chat bench on the wired, unlocked iPhone, in its own app (mobile/bench, app.ibeto.pdfbench), so iBeto stays as it is.
# Build and install it first: scripts/phone_pdf_bench_build.sh
#   scripts/phone_pdf_bench.sh models GGUF...        copy model files into the bench app (once)
#   scripts/phone_pdf_bench.sh run INPUT.json OUT.json
set -euo pipefail
DEV=${IBETO_DEVICE:-00008140-001C65E23C69801C}; APP=app.ibeto.pdfbench
copy() { xcrun devicectl device copy "$@" --device "$DEV" --domain-type appDataContainer --domain-identifier "$APP" >/dev/null; }
field() { python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ''))" "$1" "$2"; }
case $1 in
models)
  shift
  for f in "$@"; do copy to --source "$f" --destination "Documents/$(basename "$f")"; echo "copied $(basename "$f")"; done ;;
run)
  IN=$2; OUT=$3; id=$(field "$IN" runId); tmp=$(mktemp); last=""; changed=$(date +%s)
  copy to --source "$IN" --destination Documents/bench.json
  xcrun devicectl device process launch --device "$DEV" --terminate-existing --json-output "$tmp" "$APP" >/dev/null
  pid=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result']['process']['processIdentifier'])" "$tmp")
  # closed at the end: left open, it keeps the screen on and the models in memory, and the phone does not cool
  trap 'xcrun devicectl device process terminate --device "$DEV" --pid "$pid" >/dev/null 2>&1 || true' EXIT
  while :; do
    sleep 2
    if copy from --source Documents/bench_out.json --destination "$tmp" 2>/dev/null && [ "$(field "$tmp" runId)" = "$id" ]; then
      step=$(field "$tmp" step)
      if [ "$step" != "$last" ]; then last=$step; changed=$(date +%s); cp "$tmp" "$OUT"; echo "$step"; fi
      case $step in done) exit 0 ;; failed) field "$tmp" error; exit 1 ;; esac
    fi
    if [ $(( $(date +%s) - changed )) -gt 40 ]; then echo "no progress for 40 s after: ${last:-launch} (app killed?)"; exit 1; fi
  done ;;
esac
