#!/usr/bin/env bash
# Run a self-test script on the wired iPhone (mobile/src/selftest.ts) and copy the transcript back.
#   scripts/phone_selftest.sh scripts/phone/course_v1.json [OUT.json]
# The phone must be unlocked. The app consumes the script on launch and writes selftest_out.json after every step.
set -euo pipefail
SCRIPT=$1; OUT=${2:-/tmp/selftest_out.json}
DEV=${IBETO_DEVICE:-00008140-001C65E23C69801C}; APP=app.ibeto.tutor
cp() { xcrun devicectl device copy "$@" --device "$DEV" --domain-type appDataContainer --domain-identifier "$APP" >/dev/null; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
run_id=$(uuidgen)
python3 - "$SCRIPT" "$work/input.json" "$run_id" <<'PY'
import json, sys
from pathlib import Path
script = json.loads(Path(sys.argv[1]).read_text())
script["runId"] = sys.argv[3]
Path(sys.argv[2]).write_text(json.dumps(script))
PY
total=$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))['steps']))" "$SCRIPT")
mkdir -p "$(dirname "$OUT")"
cp to --source "$work/input.json" --destination Documents/selftest.json
xcrun devicectl device process launch --device "$DEV" --terminate-existing "$APP" >/dev/null
start=$(date +%s)
while :; do
  sleep 3
  if cp from --source Documents/selftest_out.json --destination "$work/result.json" 2>/dev/null; then
    done=$(python3 -c "import json,sys; r=json.load(open(sys.argv[1])); print(r['done'] if r.get('runId')==sys.argv[2] else 0)" "$work/result.json" "$run_id" 2>/dev/null || echo 0)
    if [ "$done" -gt 0 ]; then command cp "$work/result.json" "$OUT"; fi
    echo "step $done/$total ($(( $(date +%s) - start ))s)"
    [ "$done" = "$total" ] && break
  fi
  [ $(( $(date +%s) - start )) -gt ${IBETO_SELFTEST_TIMEOUT:-1800} ] && { echo "timeout"; exit 1; }
done
python3 "$(dirname "$0")/phone/check_transcript.py" "$work/input.json" "$OUT"   # input.json carries this runId
echo "transcript: $OUT"
