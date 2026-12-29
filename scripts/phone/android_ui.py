"""Drive iBeto's Release UI on an Android QA emulator through adb (uiautomator dump + injected taps)."""

import json
import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "com.ibeto"
# chat-<id> test ids, by the English name the app shows; the course registry (mobile/assets/packs.json) owns them
COURSE_IDS = {e["names"]["English"]: lang for lang, e in json.loads(
    (Path(__file__).resolve().parents[2] / "mobile/assets/packs.json").read_text(encoding="utf-8")).items()}
DEFAULT_ADB = shutil.which("adb") or str(
    Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk")) / "platform-tools/adb")


_KANA = ("あa いi うu えe おo かka きki くku けke こko さsa しshi すsu せse そso たta ちchi つtsu てte とto なna にni "
         "ぬnu ねne のno はha ひhi ふfu へhe ほho まma みmi むmu めme もmo やya ゆyu よyo らra りri るru れre ろro わwa "
         "をwo んnn がga ぎgi ぐgu げge ごgo ざza じji ずzu ぜze ぞzo だda ぢdi づdu でde どdo ばba びbi ぶbu べbe ぼbo "
         "ぱpa ぴpi ぷpu ぺpe ぽpo っxtu ゃxya ゅxyu ょxyo ぁxa ぃxi ぅxu ぇxe ぉxo 。. 、, ー- ？? ！!")
KEYS = {k[0]: k[1:] for k in _KANA.split()}


def romaji_keys(hiragana: str) -> str:
    """The keystrokes a Japanese romaji IME composes into exactly `hiragana` (one kana at a time; small kana with
    x, ん as nn), so the IME, not this script, makes the kana."""
    return "".join(KEYS.get(c, c) for c in hiragana)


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

    GBOARD = "com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME"

    def keyboard(self, name):
        """Select a Gboard keyboard by its name ("English (US)", "日本語（QWERTY）"; the Japanese one is added in
        Gboard's settings first) and re-select the IME so it takes effect."""
        ims = self.shell("dumpsys", "input_method")
        m = re.search(rf"mSubtypeNameOverride={re.escape(name)} .*?mSubtypeHashCode=(-?\d+)", ims)
        if not m:
            raise RuntimeError(f"Gboard has no keyboard {name}: add it in Gboard settings > Languages")
        if f"@{int(m.group(1)) & 0xFFFFFFFF:x}" in ims.split("mCurrentSubtype=")[1].split()[0]:
            return
        self.shell("settings", "put", "secure", "selected_input_method_subtype", m.group(1))
        self.shell("ime", "set", self.GBOARD)
        time.sleep(0.8)

    def type(self, text):
        if "mInputShown=true" in self.shell("dumpsys", "input_method"):
            self.keyboard("English (US)")
        self.shell("input", "text", text.replace(" ", "%s").replace("'", "\\'"))

    def ids(self):
        """test id (resource-id) -> (the node's own text or content-desc, bounds) of every iBeto node that has one."""
        self.shell("uiautomator", "dump", "/data/local/tmp/ibeto-ui.xml")
        tree = ET.fromstring(self.shell("cat", "/data/local/tmp/ibeto-ui.xml"))
        return {n.get("resource-id"): (n.get("text") or n.get("content-desc") or "", n.get("bounds"))
                for n in tree.iter("node") if n.get("package") == PACKAGE and n.get("resource-id")}

    def by_id(self, test_id, timeout=20):
        deadline = time.monotonic() + timeout
        while True:
            found = self.ids().get(test_id)
            if found:
                return found
            if time.monotonic() > deadline:
                raise RuntimeError(f"No element {test_id} in iBeto")
            time.sleep(0.25)

    def on_screen(self, test_id, timeout=20):
        """(label, bounds) of a node by test id, scrolling down until it is on screen above the keyboard."""
        deadline = time.monotonic() + timeout
        while not self.ids() and time.monotonic() < deadline:  # the screen is still loading
            time.sleep(0.25)
        for _ in range(25):  # off-screen nodes are not in the dump at all: scroll until it appears
            label, bounds = self.ids().get(test_id, ("", None))
            if bounds:
                x1, y1, x2, y2 = map(int, re.findall(r"\d+", bounds))
                if 150 < y1 < y2 < self.bottom():
                    return label, (x1, y1, x2, y2)
            self.shell("input", "swipe", "540", "1500", "540", "900", "400")
            time.sleep(0.4)
        raise RuntimeError(f"{test_id} never came into view")

    def tap_id(self, test_id, timeout=20):
        _, (x1, y1, x2, y2) = self.on_screen(test_id, timeout)
        self.shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    def bottom(self):
        """The lowest y not covered by the keyboard."""
        ims = self.shell("dumpsys", "input_method")
        if "mInputShown=true" not in ims:
            return 2300
        m = re.search(r"touchable ?[rR]egion=SkRegion\(\(0,(\d+),", self.shell("dumpsys", "window", "InputMethod"))
        return int(m.group(1)) if m else 1250

    def above_keyboard(self, test_id, timeout=10):
        """The node is on screen and entirely above the open keyboard (build 5 left the message box under it)."""
        deadline = time.monotonic() + timeout
        while True:
            shown = "mInputShown=true" in self.shell("dumpsys", "input_method")
            bounds = self.ids().get(test_id, ("", None))[1]
            if shown and bounds:
                y2 = int(re.findall(r"\d+", bounds)[3])
                if y2 <= self.bottom():
                    return
            if time.monotonic() > deadline:
                raise RuntimeError(f"{test_id} not above the keyboard (keyboard shown: {shown}, bounds: {bounds}, "
                                   f"keyboard top: {self.bottom()})")
            time.sleep(0.3)

    def type_ja(self, text):
        """Type Japanese through Gboard's Japanese (QWERTY romaji) keyboard, as a learner would: romaji keystrokes the
        IME composes into hiragana, F7 to convert the composition to katakana when the text is katakana, Enter to
        commit. The kana come from the IME, not from this script."""
        hira = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)
        self.keyboard("日本語（QWERTY）")
        self.shell("input", "text", romaji_keys(hira))
        time.sleep(0.8)
        if hira != text:
            self.shell("input", "keyevent", "137")  # F7: katakana
            time.sleep(0.5)
        self.shell("input", "keyevent", "66")  # Enter: commit the composition
        time.sleep(0.5)

    def screenshot(self, path: Path):
        path.write_bytes(subprocess.run([self.adb, "-s", self.serial, "exec-out", "screencap", "-p"],
                                        capture_output=True, check=True).stdout)

    def tap_fixed(self, test_id, timeout=20):
        """Tap a node that never scrolls (tab bar, chat header) by test id."""
        _, bounds = self.by_id(test_id, timeout)
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", bounds))
        self.shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    def chapters(self):
        """A chat's chapter list: the header opens the class screen (build 8), then Chapters."""
        self.tap_fixed("open-class")
        self.tap_id("class-chapters")

    def class_row(self, row):
        """A row of the open chat's class screen (practice, words, chapters, steps, leave, credits)."""
        self.tap_fixed("open-class")
        self.tap_id(f"class-{row}")

    def to_tab(self, tab):
        """Back from a chat to the tabs, then the tab (chats, courses, profile)."""
        if "chat-back" in self.ids():
            self.tap_fixed("chat-back")
        self.tap_fixed(f"tab-{tab}")

    def open_chat(self, name):
        """A course's chat, from the chat list; its header then reads `name`."""
        self.to_tab("chats")
        self.tap_fixed(f"chat-{COURSE_IDS[name]}")
        self.by_id("chat-back")
        self.find([name], prefix=True)  # "Japanese (preview)"

    def switch(self, old, new):
        """Course language: open the other course's chat (each course has its own)."""
        self.open_chat(new)

    def switch_row(self, old, row_prefix, new):
        """As switch; `row_prefix` (an old picker row, "Japanese (preview), …") is no longer needed."""
        self.open_chat(new)

    def selected(self, test_id):
        """Whether a node (a reply-language option) is selected."""
        self.shell("uiautomator", "dump", "/data/local/tmp/ibeto-ui.xml")
        tree = ET.fromstring(self.shell("cat", "/data/local/tmp/ibeto-ui.xml"))
        return any(n.get("resource-id") == test_id and n.get("selected") == "true" for n in tree.iter("node"))

    def tap_scrolling(self, label, prefix=False):
        """Tap a row by its label, scrolling the page down until it is on screen (long lists: 14 chapters)."""
        for _ in range(20):
            try:
                return self.tap(label, 2, prefix)
            except RuntimeError:
                self.shell("input", "swipe", "540", "1800", "540", "800", "400")
        raise RuntimeError(f"{label} not found after scrolling")

    def tap_top(self, label):
        """Tap a link at the top of a scrolled page (‹ Close), scrolling back up to it."""
        for _ in range(15):
            if label in [x for x, _ in self.labels()]:
                return self.tap(label)
            self.shell("input", "swipe", "540", "700", "540", "1900", "200")
        raise RuntimeError(f"{label} not found at the top")
