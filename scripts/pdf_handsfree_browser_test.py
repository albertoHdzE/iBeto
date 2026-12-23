"""Hands-free `ibeto --pdf FILE --web --voice` in a real Chromium, with the real models:

    uv run --with playwright==1.58.0 python scripts/pdf_handsfree_browser_test.py --out F [--echo 1.0]

The microphone is a virtual one: the test plays the saved spoken questions into it (`pdf_voice_browser_test.py clips`) at any
moment, and with --echo it also hears the answers, at that share of their loudness and WITHOUT the browser's echo
cancellation, which is worse than a real loudspeaker. What this cannot show: a real room, a real voice, real echo cancellation.
"""
import argparse
import base64
import json
import statistics
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from pdf_page_browser_test import running
from pdf_voice_browser_test import ASKED, CLIPS, DATA, first_words
from playwright.sync_api import expect, sync_playwright

MIC = """(() => {
  const room = new AudioContext({sampleRate: 48000}), mic = room.createMediaStreamDestination();
  navigator.mediaDevices.getUserMedia = async () => { await room.resume(); return mic.stream.clone(); };
  const connect = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (to, ...more) {
    if (ECHO && to instanceof AudioDestinationNode && this.context !== room) {
      const c = this.context;
      if (!c.tap) {
        c.tap = c.createMediaStreamDestination();
        const loud = room.createGain();
        loud.gain.value = ECHO;
        connect.call(room.createMediaStreamSource(c.tap.stream), loud);
        connect.call(loud, mic);
      }
      connect.call(this, c.tap);
    }
    return connect.call(this, to, ...more);
  };
  window.say = b64 => {  // gives when it starts and ends, on the clock of performance.now()
    const pcm = new Int16Array(Uint8Array.from(atob(b64), c => c.charCodeAt(0)).buffer), b = room.createBuffer(1, pcm.length, 48000);
    b.getChannelData(0).set(Float32Array.from(pcm, v => v / 32768));
    const s = room.createBufferSource();
    s.buffer = b;
    connect.call(s, mic);
    s.start();
    return performance.now();
  };
})()"""


PARTS = ("interrupt", "continue", "over", "stops", "faults", "own")  # over: a pause inside a question that interrupts; stops: ways to say it; faults: the microphone goes, iBeto is slow


def clip(path: Path) -> tuple[str, float, float]:
    """(16-bit sound at 48 kHz, first and last moment of the words in ms)"""
    with wave.open(str(path)) as w:
        assert w.getframerate() == 48000
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    loud = np.flatnonzero(np.abs(x) > 0.03 * 32767)
    return base64.b64encode(x.tobytes()).decode(), loud[0] / 48, loud[-1] / 48


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--echo", type=float, default=0)
    ap.add_argument("--parts", nargs="+", choices=PARTS, default=PARTS)
    ap.add_argument("--rounds", type=int, default=1, help="of four answers heard to the end, for the test with its own voice")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp())
    said = {"stop": "Stop.", "a1": "What does the report", "a2": "call hallucinations?", "b1": "So, can you tell me please what is", "b2": "a prompt injection?",
            "s1": "Stop please.", "s2": "Okay, stop.", "s3": "Stop talking."}
    for name, text in said.items():
        subprocess.run(["say", "-v", "Samantha", "-o", tmp / f"{name}.wav", "--data-format=LEI16@48000", text], check=True)
    out = {"echo": a.echo, "answers": [], "interruptions": []}
    with running(DATA / "pdfs/nist.pdf", "--voice") as (_, url), sync_playwright() as p:
        browser = p.chromium.launch(timeout=20_000, args=["--autoplay-policy=no-user-gesture-required"])
        page = browser.new_page()
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
        page.add_init_script(MIC.replace("ECHO", str(a.echo)))
        page.goto(url)
        expect(page.locator("#free")).to_be_enabled(timeout=20_000)
        page.locator("#free").click()
        page.wait_for_function("() => mic?.flowing")
        page.wait_for_timeout(500)
        turns = lambda: page.evaluate("async () => (await fetch('turns')).json()")
        last = lambda n: page.evaluate("n => performance.getEntriesByName(n).at(-1)?.startTime ?? 0", n)
        playing = "() => turn && sound.state === 'running' && turn.next - sound.currentTime > 0"

        def question(i: str, over: bool):
            sound, first, end = clip(CLIPS / f"{i}.wav")
            before, n = last("heard"), len(turns())
            start = page.evaluate("say", sound)
            if over:
                page.wait_for_function("t => (performance.getEntriesByName('waits').at(-1)?.startTime ?? 0) > t && sound.state === 'suspended'", arg=start, timeout=5_000)
                out["interruptions"].append({"by": i, "ms": last("waits") - start - first})
            page.wait_for_function("t => (performance.getEntriesByName('heard').at(-1)?.startTime ?? 0) > t", arg=max(before, start), timeout=30_000)
            ms = last("heard") - start - end
            page.wait_for_function("() => turn === null || turn.done", timeout=60_000)
            said = turns()
            assert len(said) == n + 1, [t["question"] for t in said[n:]]
            asked = next(x[3] for x in ASKED if x[0] == i)
            out["answers"].append({"id": i, "asked": asked, "heard": said[-1]["question"], "answer": said[-1]["answer"], "ms": ms,
                                   "first_words_heard": first_words(asked) == first_words(said[-1]["question"])})
            print(f"{i}: {ms:.0f} ms from the last word to the first sound{', interrupting' if over else ''}; heard {said[-1]['question']}", flush=True)

        if "interrupt" in a.parts and a.echo <= 0.2:  # louder than that a person cannot be told from the echo, and only Stop interrupts
            question("ni1", False)
            for i in ("ni4", "ni7", "ni10", "ni1", "ni4"):  # each while the answer before is being spoken
                page.wait_for_function(playing, timeout=10_000)
                page.wait_for_timeout(700)
                question(i, True)
            page.wait_for_function(playing, timeout=10_000)
            n = len(turns())
            start = page.evaluate("say", clip(tmp / "stop.wav")[0])
            page.wait_for_function("() => turn === null", timeout=8_000)
            page.wait_for_timeout(1500)
            out["stopped_after_ms"] = page.evaluate("performance.now()") - start - 1500
            assert len(turns()) == n and page.evaluate("held === null")
        def speaking():  # an answer that can be interrupted
            page.wait_for_function("() => turn === null && !held && !busy", timeout=90_000)
            question("ni4", False)
            page.wait_for_function(playing, timeout=10_000)

        out["continued_over"], out["stops"] = [], []
        for one, two, pause in (("a1", "a2", 700), ("a1", "a2", 900), ("a1", "a2", 1100), ("b1", "b2", 1000), ("b1", "b2", 1900)) * ("over" in a.parts):
            speaking()
            n, before = len(turns()), last("heard")
            (sound, _, end), (rest, first, _) = clip(tmp / f"{one}.wav"), clip(tmp / f"{two}.wav")
            page.evaluate("say", sound)
            page.wait_for_timeout(end + pause - first)
            page.evaluate("say", rest)
            page.wait_for_function("t => (performance.getEntriesByName('heard').at(-1)?.startTime ?? 0) > t", arg=before, timeout=30_000)
            page.wait_for_function("() => turn === null || turn.done", timeout=60_000)
            new = [t["question"] for t in turns()[n:]]
            out["continued_over"].append({"pause_ms": pause, "questions": new})
            print("interrupting, pause", pause, "ms:", new, flush=True)
            assert len(new) == 1 and set(said[two].lower().split()) <= set(new[0].lower().split()), new
            page.evaluate("hush()")
        for name in ("s1", "s2", "s3") * ("stops" in a.parts):
            speaking()
            n = len(turns())
            page.evaluate("say", clip(tmp / f"{name}.wav")[0])
            page.wait_for_function("() => turn === null && !held", timeout=4_000)
            page.wait_for_timeout(1000)
            assert len(turns()) == n
            out["stops"].append(said[name])
            print("stopped by", said[name], flush=True)
        if "faults" in a.parts:
            page.wait_for_function("() => turn === null && !held && !busy", timeout=90_000)
            page.evaluate("() => { const f = fetch; let once = true; window.fetch = async (u, o) => { if (once && String(u).startsWith('follow')) { once = false; await new Promise(r => setTimeout(r, 7000)); } return f(u, o); }; }")
            page.wait_for_timeout(9000)
            assert page.evaluate("following !== null"), "iBeto slow for 7 s: it stopped listening"
            page.evaluate("() => { const t = mic.stream.getTracks()[0]; t.stop(); t.onended(); }")  # what the browser calls when the device goes
            page.wait_for_function("() => following && mic?.flowing", timeout=5_000)
            question("ni1", False)
            page.evaluate("() => { hush(); navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('gone', 'NotFoundError'); }; const t = mic.stream.getTracks()[0]; t.stop(); t.onended(); }")
            page.wait_for_function("() => !following && document.querySelector('#free').getAttribute('aria-pressed') === 'false' && document.querySelector('#notice').textContent")
            print("iBeto slow, microphone changed, microphone gone: ok", flush=True)
            page.reload()
            expect(page.locator("#free")).to_be_enabled(timeout=20_000)
            page.locator("#free").click()
            page.wait_for_function("() => mic?.flowing")
            page.wait_for_timeout(500)
        # a pause inside a question, up to the moment at which the answer is heard: one question
        out["continued"] = []
        for one, two, pause in (("a1", "a2", 700), ("a1", "a2", 800), ("a1", "a2", 900), ("a1", "a2", 1100), ("a1", "a2", 1500), ("b1", "b2", 1000), ("b1", "b2", 1900)) * ("continue" in a.parts):
            page.wait_for_function("() => turn === null && !held", timeout=90_000)
            n, before = len(turns()), last("heard")
            (sound, _, end), (rest, first, _) = clip(tmp / f"{one}.wav"), clip(tmp / f"{two}.wav")
            page.evaluate("say", sound)
            page.wait_for_timeout(end + pause - first)
            page.evaluate("say", rest)
            page.wait_for_function("t => (performance.getEntriesByName('heard').at(-1)?.startTime ?? 0) > t", arg=before, timeout=30_000)
            page.wait_for_function("() => turn === null || turn.done", timeout=60_000)
            new = [t["question"] for t in turns()[n:]]
            out["continued"].append({"pause_ms": pause, "questions": new})
            print("pause", pause, "ms:", new, flush=True)
            assert first_words(new[0]) == first_words(said[one]) and set(said[two].lower().split()) <= set(new[0].lower().split()), new  # no word lost
            assert len(new) == 1 and page.locator(".question").count() == n + 1 == page.evaluate("known"), new
            page.evaluate("hush()")
        # its own voice, heard to the end: no question may come of it
        out["own_voice"] = {"answers": 0, "seconds": 0, "questions_made_up": 0, "pauses": 0, "without_listening": 0}
        out["made_up"] = []
        for i in ("ni1", "ni4", "ni7", "ni10") * a.rounds * ("own" in a.parts):
            question(i, False)
            n, began = len(turns()), page.evaluate("() => { window.deaf = false; return performance.now(); }")
            page.wait_for_function("() => { window.deaf = turn ? turn.deaf : window.deaf; return turn === null && !held; }", timeout=180_000)
            page.wait_for_timeout(2000)
            for k, v in (("answers", 1), ("seconds", (page.evaluate("performance.now()") - began) / 1000 - 2), ("questions_made_up", len(turns()) - n),
                         ("without_listening", page.evaluate("+deaf")),
                         ("pauses", page.evaluate("t => performance.getEntriesByName('waits').filter(e => e.startTime > t).length", began))):
                out["own_voice"][k] += v
            out["made_up"] += [(t["question"], out["answers"][-1]["answer"]) for t in turns()[n:]]
        page.locator("#free").click()
        expect(page.locator("#hold")).to_be_visible()
        assert not problems, problems
        browser.close()
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    ms = [x["ms"] for x in out["interruptions"]]
    print("first word to silence:", [round(x) for x in ms], "| last word to first sound, median", round(statistics.median([x["ms"] for x in out["answers"]] or [0])),
          "| stop after", round(out.get("stopped_after_ms", 0)), "| own voice", out["own_voice"], "| first words", sum(x["first_words_heard"] for x in out["answers"]), "of", len(out["answers"]))
    assert not out["own_voice"]["questions_made_up"] and all(x["first_words_heard"] for x in out["answers"])


if __name__ == "__main__":
    main()
