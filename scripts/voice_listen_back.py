"""Second half of the voice bake-off (after scripts/bench_voice.py).

    uv run --with soundfile,scipy python scripts/voice_listen_back.py check OUT_DIR  # Whisper writes down each clip: error rate
    uv run --with soundfile,scipy python scripts/voice_listen_back.py page OUT_DIR   # blind page OUT_DIR/blind/index.html

check: a high error rate means wrong, missing or invented words. It says nothing about naturalness, and Whisper's own
errors are in it. page: random order, neutral file names, same loudness; the key is OUT_DIR/blind_key.json, outside
the page's folder. The page saves the listener's marks as a file; it sends nothing.
"""
import json
import random
import re
import shutil
import sys
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf
from bench_voice import TEXTS
from scipy.signal import resample_poly

NAMES = {"en": "English", "de": "German", "fr": "French", "es": "Spanish", "ja": "Japanese"}
RMS = 0.06  # one loudness for all clips: listeners prefer the louder of two equal voices


def letters(s: str) -> str:
    """Letters only; the texts' one number counts the same as a word and as digits (Whisper writes 12)."""
    s = re.sub("twelve|zwölf|douze|doce|十二", "12", unicodedata.normalize("NFKC", s).lower())
    return re.sub(r"[\W_]+", "", s)


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def clips(root: Path):
    return sorted(p for p in root.glob("*/*.wav") if p.parent.name != "blind")


def check(root: Path):
    from ibeto.audio.stt import WhisperSTT
    stt, f = WhisperSTT(), root / "listen_back.json"
    done = json.loads(f.read_text()) if f.exists() else {}
    for p in clips(root):
        key, lang = f"{p.parent.name}/{p.stem}", p.stem
        stamp = p.stat().st_mtime
        if done.get(key, {}).get("mtime") == stamp:
            continue
        wav, sr = sf.read(p, dtype="float32")
        heard = stt.transcribe(resample_poly(wav, 16000, sr).astype(np.float32), lang)
        done[key] = {"mtime": stamp, "heard": heard}
    for key, d in done.items():
        ref = letters(TEXTS[key.split("/")[1]])
        d["cer"] = round(distance(ref, letters(d["heard"])) / len(ref), 3)
    f.write_text(json.dumps(done, indent=1, ensure_ascii=False))
    engines = sorted({k.split("/")[0] for k in done})
    print("CER       ", *(f"{x:>6}" for x in NAMES))
    for e in engines:
        print(f"{e:10}", *(f"{done[f'{e}/{x}']['cer']:6.3f}" if f"{e}/{x}" in done else "     -" for x in NAMES))


def page(root: Path):
    out = root / "blind"
    if out.exists():
        shutil.rmtree(out)  # only ever holds this function's own output
    out.mkdir()
    items = clips(root)
    random.SystemRandom().shuffle(items)
    key, by_lang = {}, {x: [] for x in NAMES}
    for n, p in enumerate(items, 1):
        wav, sr = sf.read(p, dtype="float32")
        wav = wav * (RMS / max(float(np.sqrt(np.mean(wav**2))), 1e-6))
        name = f"clip{n:02}"
        sf.write(out / f"{name}.wav", np.clip(wav, -1, 1), sr)
        key[name] = f"{p.parent.name}/{p.stem}"
        by_lang[p.stem].append(name)
    (root / "blind_key.json").write_text(json.dumps(key, indent=1))
    body = "".join(
        f"<h2>{NAMES[x]}</h2><p class=t lang={x}>{TEXTS[x]}</p>" + "".join(
            f"<div class=c><b>{n}</b><audio controls preload=none src={n}.wav></audio><span>"
            + "".join(f"<label><input type=radio name={n} value={v}>{v}</label>" for v in range(1, 6))
            + f"</span><input type=text data-n={n} aria-label='Note for {n}' placeholder='wrong word, accent…'></div>"
            for n in names) for x, names in by_lang.items() if names)
    (out / "index.html").write_text("""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width"><title>Which voice sounds most human?</title><style>
body{font:16px/1.5 system-ui;max-width:860px;margin:2rem auto;padding:0 1rem;color-scheme:light dark}
.t{opacity:.75}.c{display:flex;flex-wrap:wrap;gap:.75rem;align-items:center;padding:.5rem 0;border-top:1px solid #8884}
label{padding:.4rem}input[type=text]{flex:1;min-width:10rem;font:inherit}button{font:inherit;padding:.6rem 1rem;margin:2rem 0}
</style><h1>Which voice sounds most human?</h1><p>1 = robot, 5 = like a person talking to you. Every clip in a language
says the same text. The engine names are hidden and the order is random. Marks stay in this browser until you save them.</p>
""" + body + """<button id=s>Save my marks</button><script>
const K='voice-marks',m=JSON.parse(localStorage[K]||'{}');
for(const i of document.querySelectorAll('input')){const n=i.dataset.n||i.name,f=i.dataset.n?'note':'mark';
 if(f=='note')i.value=m[n]?.note||'';else i.checked=m[n]?.mark==i.value;
 i.oninput=()=>{(m[n]??={})[f]=f=='mark'?+i.value:i.value;localStorage[K]=JSON.stringify(m)}}
s.onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(m,null,1)]));
 a.download='voice_marks.json';a.click()}</script></html>""")
    print(len(items), "clips:", out / "index.html")


if __name__ == "__main__":
    {"check": check, "page": page}[sys.argv[1]](Path(sys.argv[2]).expanduser())
