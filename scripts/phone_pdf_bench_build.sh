#!/usr/bin/env bash
# Build and install the phone bench app (mobile/bench) next to iBeto, never over it.
set -euo pipefail
DEV=${IBETO_DEVICE:-00008140-001C65E23C69801C}; OUT=~/ibeto-data/pdfchat/xcode
cd "$(dirname "$0")/../mobile/ios"
xcodebuild -workspace IBeto.xcworkspace -scheme IBeto -configuration Release -destination "id=$DEV" -derivedDataPath "$OUT" \
  -allowProvisioningUpdates PRODUCT_BUNDLE_IDENTIFIER=app.ibeto.pdfbench ENTRY_FILE=bench/index.js \
  COMPILER_INDEX_STORE_ENABLE=NO build > /tmp/pb_build.log 2>&1 || { grep -E 'error:' /tmp/pb_build.log | sort -u | head; exit 1; }
A="$OUT/Build/Products/Release-iphoneos/IBeto.app"   # its own name on the home screen, then signed again
/usr/libexec/PlistBuddy -c 'Set CFBundleDisplayName PDF bench' "$A/Info.plist"
codesign --force --sign "$(codesign -dvv "$A" 2>&1 | sed -n 's/^Authority=//p' | head -1)" \
  --preserve-metadata=identifier,entitlements,flags "$A" 2>/dev/null
xcrun devicectl device install app --device "$DEV" "$A" >/dev/null
echo installed
