"""`ibeto --pdf FILE --web --voice` in a real Chromium: spoken development questions go into its microphone, and the time
is taken from letting go of the button to the first sound.

    ~/ibeto-data/voice-bench/venv/bin/python scripts/pdf_voice_browser_test.py clips     (once: the questions, spoken by Qwen3-TTS)
    uv run --with playwright==1.58.0 python scripts/pdf_voice_browser_test.py ask --doc en|es|nist --out F

Every third development question, as in `bench_pdf_chat.py latency`. The speaker is synthetic and there is no room or noise:
real voices will be recognised less well. The end is the time at which the browser says the sound leaves the computer
(outputLatency), not a recording of the loudspeaker.
"""
import argparse
import json
import re
import statistics
import tempfile
import wave
from pathlib import Path

from pdf_chat_questions import Q

DATA = Path.home() / "ibeto-data/pdfchat"
CLIPS = DATA / "spoken"
ASKED = Q[::3]
LEAD, TAIL = 0.4, 0.4  # seconds of silence around the words
WAIT = 3.0  # more silence before, while the page opens the microphone


def clips(_):
    import numpy as np
    from bench_voice import ENGINES
    from scipy.signal import resample_poly
    CLIPS.mkdir(exist_ok=True)
    synth = ENGINES["qwen06"](None)
    for i, _, lang, q, *_ in ASKED:
        wav, sr, _ = synth(q, {"English": "en", "German": "de", "French": "fr", "Spanish": "es"}[lang])
        loud = resample_poly(wav, 48000, sr)
        loud = np.concatenate([np.zeros(int(48000 * LEAD)), 0.6 * loud / np.abs(loud).max(), np.zeros(int(48000 * TAIL))])
        with wave.open(str(CLIPS / f"{i}.wav"), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", ""))
            w.writeframes((loud * 32767).astype("<i2").tobytes())
        print(i, round(len(loud) / 48000, 1), "s", q)


def first_words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())[:2]


def ask(a):
    import numpy as np
    from pdf_page_browser_test import running
    from playwright.sync_api import expect, sync_playwright
    rows, tmp = [], Path(tempfile.mkdtemp())
    with running(DATA / f"pdfs/{a.doc}.pdf", "--voice") as (_, url), sync_playwright() as p:
        for i, _, _, q, _, ref in (x for x in ASKED if x[1] == a.doc):
            clip = CLIPS / f"{i}.wav"
            with wave.open(str(clip)) as w:
                said = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
            onset = WAIT + np.argmax(np.abs(said) > 0.03 * 32767) / 48000  # the first word, after the microphone opens
            seconds, clip = WAIT + len(said) / 48000, tmp / clip.name
            with wave.open(str(clip), "wb") as w:
                w.setparams((1, 2, 48000, 0, "NONE", ""))
                w.writeframes(bytes(int(2 * 48000 * WAIT)) + said.tobytes())
            browser = p.chromium.launch(timeout=20_000, args=[  # one browser a question: the file is given at the start
                "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={clip}%noloop"])
            page = browser.new_page()
            problems = []
            page.on("pageerror", lambda e, problems=problems: problems.append(str(e)))
            page.on("console", lambda m, problems=problems: problems.append(m.text) if m.type == "error" else None)
            if a.lose:  # the planted fault: the start of the recording never arrives
                page.route("**/listen", lambda r: r.continue_(post_data=r.request.post_data_buffer[2 * int(16000 * a.lose):]))
            page.goto(url)
            hold = page.locator("#hold")
            expect(hold).to_be_enabled()
            hold.hover()
            # the speaker starts at the moment of the press, without waiting for "Listening…"
            left = """t => new Promise(done => { const look = () => { const m = performance.getEntriesByName('microphone')[0];
                m ? setTimeout(done, m.startTime + 1000 * t - performance.now()) : setTimeout(look, 5); }; look(); })"""
            page.evaluate(left, onset)
            page.mouse.down()
            expect(hold).to_have_text("Listening…")
            page.evaluate(left, seconds)
            page.mouse.up()
            page.wait_for_function("() => performance.getEntriesByName('heard').length", timeout=20_000)
            expect(page.locator("#quiet")).to_be_visible()
            page.wait_for_function("() => turn === null || turn.done", timeout=60_000)  # all sound made, not yet all heard
            got = page.evaluate("""() => { const at = n => performance.getEntriesByName(n).at(-1).startTime;
                const net = n => performance.getEntriesByType('resource').filter(e => e.name.endsWith(n)).at(-1);
                return {ms: at('heard') - at('released'), pressed_s: (at('pressed') - at('microphone')) / 1000, listen_ms: net('/listen').duration, out_ms: 1000 * (sound.outputLatency || sound.baseLatency),
                        first_ms: net('/ask').responseStart - net('/ask').startTime, asked_ms: net('/ask').startTime - at('released'), gaps: performance.getEntriesByName('gap').length,
                        answer_s: turn ? turn.next - sound.currentTime : 0}; }""")
            page.locator("#quiet").click()
            expect(page.locator("#quiet")).to_be_hidden()
            assert page.evaluate("() => turn === null") and not problems, problems
            turn = page.evaluate("async () => (await fetch('turns')).json()")[-1]
            browser.close()
            rows.append({"id": i, "asked": q, "heard": turn["question"], "answer": turn["answer"], "pages": turn["pages"], "ref": ref, "lost_s": a.lose, "first_words_heard": first_words(q) == first_words(turn["question"]), **got})
            print(f"{i}: {got['ms']:.0f} ms (listening {got['listen_ms']:.0f}, question sent at {got['asked_ms']:.0f}, sound's way out {got['out_ms']:.0f}), gaps {got['gaps']}, pressed {1000 * (got["pressed_s"] - onset):+.0f} ms from the first word\n  asked  {q}\n  heard  {turn['question']}\n"
                  f"  answer {turn['answer']}\n  ref    {ref}", flush=True)
    a.out.write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    print(len(rows), "questions; median", round(statistics.median(r["ms"] for r in rows)), "ms, slowest", round(max(r["ms"] for r in rows)))
    kept = sum(r["first_words_heard"] for r in rows)
    print("first two words heard in", kept, "of", len(rows))
    assert rows and (kept < len(rows) if a.lose else kept == len(rows)), "a planted loss was not noticed" if a.lose else "first words lost"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(required=True)
    sub.add_parser("clips").set_defaults(run=clips)
    s = sub.add_parser("ask")
    s.add_argument("--doc", choices=("en", "es", "nist"), required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--lose", type=float, default=0, help="plant a fault: drop this many seconds from the start of each recording")
    s.set_defaults(run=ask)
    a = ap.parse_args()
    a.run(a)
