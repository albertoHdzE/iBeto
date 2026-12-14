#!/usr/bin/env bash
# Run a self-test script on the wired iPhone (mobile/src/selftest.ts) and copy the transcript back.
#   scripts/phone_selftest.sh scripts/phone/course_v1.json [OUT.json]
# The phone must be unlocked. The app consumes the script on launch and writes selftest_out.json after every step.
set -euo pipefail
SCRIPT=$1; OUT=${2:-/tmp/selftest_out.json}
DEV=${IBETO_DEVICE:-00008140-001C65E23C69801C}; APP=app.ibeto.tutor
cp() { xcrun devicectl device copy "$@" --device "$DEV" --domain-type appDataContainer --domain-identifier "$APP" >/dev/null; }
total=$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))['steps']))" "$SCRIPT")
rm -f "$OUT"
cp to --source "$SCRIPT" --destination Documents/selftest.json
xcrun devicectl device process launch --device "$DEV" --terminate-existing "$APP" >/dev/null
start=$(date +%s)
while :; do
  sleep 20
  if cp from --source Documents/selftest_out.json --destination "$OUT" 2>/dev/null; then
    done=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['done'])" "$OUT" 2>/dev/null || echo 0)
    echo "step $done/$total ($(( $(date +%s) - start ))s)"
    [ "$done" = "$total" ] && break
  fi
  [ $(( $(date +%s) - start )) -gt ${IBETO_SELFTEST_TIMEOUT:-1800} ] && { echo "timeout"; exit 1; }
done
echo "transcript: $OUT"
