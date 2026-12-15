"""Drive the real iPhone through macOS iPhone Mirroring: screenshot, tap, type.

The phone must be locked (Mirroring refuses an iPhone in use); taps go to window-relative points.
    python3 scripts/phone/iphone_mirror.py shot /tmp/x.png
    python3 scripts/phone/iphone_mirror.py tap 160 100
    python3 scripts/phone/iphone_mirror.py type "Bonjour"
"""

import ctypes
import ctypes.util
import subprocess
import sys
import time

APP = "iPhone Mirroring"
cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics"))


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, Point, ctypes.c_uint32]
cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
cg.CFRelease.argtypes = [ctypes.c_void_p]


def osa(script):
    return subprocess.check_output(["osascript", "-e", script], text=True).strip()


def window(timeout=30):
    """Mirroring drops its window for a few seconds when the app is relaunched; wait for it."""
    deadline = time.monotonic() + timeout
    while True:
        subprocess.run(["open", "-a", APP], check=True)
        time.sleep(0.4)
        try:
            return [int(v) for v in osa(
                f'tell application "System Events" to get {{position, size}} of window 1 of process "{APP}"'
            ).replace(" ", "").split(",")]
        except subprocess.CalledProcessError:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)


def shot(path):
    x, y, w, h = window()
    subprocess.run(["screencapture", "-x", "-R", f"{x},{y},{w},{h}", path], check=True)


def tap(px, py):
    x, y, _, _ = window()
    at = Point(x + px, y + py)
    for kind in (1, 2):  # left mouse down, up
        event = cg.CGEventCreateMouseEvent(None, kind, at, 0)
        cg.CGEventPost(0, event)
        cg.CFRelease(event)
        time.sleep(0.08)


def type_text(text):
    """Word by word with a real space key: Mirroring drops spaces sent inside one keystroke string."""
    window()
    words = text.split(" ")
    for i, word in enumerate(words):
        if word:
            osa('tell application "System Events" to keystroke "' + word.replace('"', '\\"') + '"')
        if i < len(words) - 1:
            osa('tell application "System Events" to key code 49')
        time.sleep(0.05)


def clear():
    """Select all and delete in the focused field."""
    window()
    osa('tell application "System Events" to keystroke "a" using command down')
    osa('tell application "System Events" to key code 51')


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    {"shot": lambda: shot(rest[0]), "tap": lambda: tap(float(rest[0]), float(rest[1])),
     "type": lambda: type_text(rest[0]), "clear": clear}[cmd]()
