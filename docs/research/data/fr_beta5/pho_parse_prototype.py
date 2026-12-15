"""prototype: phonetics page as an event stream"""
import html, re, sys
from html.parser import HTMLParser
from pathlib import Path

BLOCK = {"p", "div", "br", "h1", "h2", "h3", "h4", "center"}

class Events(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ev = []          # (kind, value)
        self.buf = []
        self.skip = 0
        self.table = 0
        self.lists = 0
        self.in_audio = False
        self.head = None
    def flush(self, kind=None):
        text = " ".join("".join(self.buf).split())
        self.buf = []
        if text:
            k = kind or ("ROW" if (self.table or self.lists) else "TEXT")
            if self.head is not None:
                k = "HEAD"
            self.ev.append((k, text))
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1; return
        if tag == "audio":
            self.flush(); self.in_audio = True; return
        if tag == "source" and self.in_audio:
            self.ev.append(("AUDIO", a.get("src"))); return
        if tag == "table": self.flush(); self.table += 1
        elif tag in ("ol", "ul"): self.flush(); self.lists += 1
        elif tag in ("tr", "li"): self.flush()
        elif tag in ("td", "th"): self.buf.append(" ")
        elif tag == "h2" or (tag == "span" and "phd" in (a.get("class") or "")):
            self.flush(); self.head = tag
        elif tag in BLOCK: self.flush()
    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1; return
        if tag == "audio": self.in_audio = False; return
        if self.head == tag:
            self.flush(); self.head = None; return
        if tag == "table": self.flush(); self.table -= 1
        elif tag in ("ol", "ul"): self.flush(); self.lists -= 1
        elif tag in ("tr", "li"): self.flush()
        elif tag in ("td", "th"): self.buf.append(" ")
        elif tag in BLOCK: self.flush()
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in ("audio",): self.in_audio = False
    def handle_data(self, d):
        if not self.skip:
            self.buf.append(d)

def events(path):
    t = path.read_text(encoding="utf-8")
    i = t.index(">", t.index("field--name-body")) + 1
    body = t[i:t.index("</article>", i)]
    p = Events(); p.feed(body); p.flush()
    return p.ev

if __name__ == "__main__":
    for n in map(int, sys.argv[1:]):
        print("=====", n)
        for k, v in events(Path(f"~/ibeto-data/raw/fi/pho/{n:02}.html").expanduser()):
            print(f"  {k:5} {v[:140]}")

EXAMPLE_END = re.compile(r"^(\d+\.\s+\D|[A-D]\.\s)|:$")
def clips(ev):
    out, i, cue = [], 0, []
    while i < len(ev):
        k, v = ev[i]
        if k == "AUDIO":
            lines, j = [], i + 1
            while j < len(ev) and ev[j][0] == "ROW":
                lines.append(ev[j][1]); j += 1
            if not lines:
                while j < len(ev) and ev[j][0] == "TEXT" and not EXAMPLE_END.search(ev[j][1]) and len(ev[j][1]) <= 100 \
                        or (j < len(ev) and ev[j] == ("TEXT", "example:")):
                    if ev[j][1] != "example:":
                        lines.append(re.sub(r"^example:\s*", "", ev[j][1]))
                    j += 1
            out.append({"audio": v.rsplit("/", 1)[1][:-4], "cue": cue[-2:], "lines": lines})
            cue, i = [], j
            continue
        if k in ("TEXT", "HEAD") and v != "Answers ...":
            cue.append(v)
        i += 1
    return out

if __name__ == "__main__" and len(sys.argv) == 1:
    for n in range(14):
        print("=====", n)
        for c in clips(events(Path(f"~/ibeto-data/raw/fi/pho/{n:02}.html").expanduser())):
            print("  ", c["audio"], "| CUE:", " // ".join(c["cue"])[-110:])
            print("        ", " / ".join(c["lines"])[:230])
