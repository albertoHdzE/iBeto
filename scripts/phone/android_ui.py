"""Drive iBeto's Release UI on an Android QA emulator through adb (uiautomator dump + injected taps)."""

import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "com.ibeto"
DEFAULT_ADB = shutil.which("adb") or str(
    Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk")) / "platform-tools/adb")


class Device:
    def __init__(self, serial: str, adb: str = DEFAULT_ADB):
        if not serial.startswith("emulator-"):
            raise SystemExit("These tests reset iBeto's state. Supply a QA emulator serial.")
        self.serial, self.adb = serial, adb

    def run(self, *params, check=True):
        return subprocess.run([self.adb, "-s", self.serial, *params], text=True, capture_output=True, check=check).stdout

    def shell(self, *params):
        return self.run("shell", *params)

    def launch(self):
        self.shell("am", "force-stop", PACKAGE)
        self.shell("am", "start", "-n", f"{PACKAGE}/.MainActivity")

    def labels(self):
        """(label, bounds) of every iBeto node: text, content-desc or hint."""
        self.shell("uiautomator", "dump", "/data/local/tmp/ibeto-ui.xml")
        tree = ET.fromstring(self.shell("cat", "/data/local/tmp/ibeto-ui.xml"))
        return [(label, node.get("bounds")) for node in tree.iter("node") if node.get("package") == PACKAGE
                for label in (node.get("text"), node.get("content-desc"), node.get("hint")) if label]

    @staticmethod
    def _match(label, wanted, prefix, contains):
        return wanted in label if contains else label.startswith(wanted) if prefix else label == wanted

    def find(self, labels, timeout=45, prefix=False, contains=False):
        """The first node whose label is one of `labels` (or starts with / contains one)."""
        deadline = time.monotonic() + timeout
        while True:
            for label, bounds in self.labels():
                if any(self._match(label, w, prefix, contains) for w in labels):
                    return label, bounds
            if time.monotonic() > deadline:
                raise RuntimeError(f"Could not find {labels} in iBeto")
            time.sleep(0.25)

    def gone(self, labels, timeout=45, prefix=False, contains=False):
        deadline = time.monotonic() + timeout
        while any(any(self._match(label, w, prefix, contains) for w in labels) for label, _ in self.labels()):
            if time.monotonic() > deadline:
                raise RuntimeError(f"{labels} still shown")
            time.sleep(0.5)

    def tap(self, label, timeout=45, prefix=False):
        _, bounds = self.find([label], timeout, prefix)
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", bounds))
        self.shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    def type(self, text):
        self.shell("input", "text", text.replace(" ", "%s").replace("'", "\\'"))

    def screenshot(self, path: Path):
        path.write_bytes(subprocess.run([self.adb, "-s", self.serial, "exec-out", "screencap", "-p"],
                                        capture_output=True, check=True).stdout)

    def switch(self, old, new):
        """Course language: tap the header's course name, pick another."""
        self.tap(old)
        self.find(["Course language"])
        self.tap(new)
        self.find(["Credits"])
        self.find([new])
