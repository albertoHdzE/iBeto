"""Check course switching through the Release UI on a QA emulator with both packs installed.

    python3 scripts/phone/android_switch_test.py --serial emulator-5554 [--during-reply]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phone.android_ui import DEFAULT_ADB, Device  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--adb", default=DEFAULT_ADB)
    parser.add_argument("--during-reply", action="store_true",
                        help="also switch while the model is writing a reply (downloads the model if absent)")
    args = parser.parse_args()
    if not args.serial.startswith("emulator-"):
        parser.error("This test resets the current lesson. Supply a QA emulator serial.")
    dev = Device(args.serial, args.adb)

    dev.launch()
    original, _ = dev.find(["German", "French"])
    other = "French" if original == "German" else "German"
    dev.switch(original, other)
    dev.launch()
    dev.find([other])
    dev.switch(other, original)
    print(f"Passed {original} → {other} → relaunch → {original}")
    if args.during_reply:
        ready = "Message iBeto…"
        if dev.find(["Download model", ready], 120)[0] == "Download model":
            dev.tap("Download model")
        dev.tap(ready, 3600)  # 1.8 GB download, then the model loads
        dev.shell("input", "text", "Please%swrite%sa%slong%sstory%sabout%sa%strip%sto%sBerlin.")
        dev.tap("Send")
        dev.find(["Stop"], 300)
        pid = dev.shell("pidof", "com.ibeto").strip()
        dev.switch(original, other)
        dev.find(["Send"])
        if dev.shell("pidof", "com.ibeto").strip() != pid:
            raise RuntimeError("iBeto restarted while switching during a reply")
        dev.switch(other, original)
        print(f"Passed {original} → {other} while the model was replying → {original}")


if __name__ == "__main__":
    main()
