"""`ibeto --pdf FILE --web` driven in real browsers, with the real models and a development PDF:

    uv run --with playwright==1.58.0 python scripts/pdf_page_browser_test.py [--browsers chromium webkit] [--shots DIR]

Development questions only. Needs the browsers of `playwright install`.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from ibeto.packs.lesson_path import pdf_page_png

PDF = Path.home() / "ibeto-data/pdfchat/pdfs/en.pdf"
QUESTION, FOLLOW_UP = "How many students took part in the first experiment?", "And what is a Rebus puzzle?"
TOP = """n => { const p = document.getElementById(`page-${n}`), d = document.getElementById('document');
              return p.getBoundingClientRect().top - d.getBoundingClientRect().top; }"""


def drive(page, url: str, shots: Path | None, name: str, first: bool) -> int:
    """All checks in one browser; gives the number of page buttons pressed."""
    problems, asked = [], []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: asked.append(r.url))
    page.goto(url)
    box, send, answers = page.get_by_label("Your question"), page.get_by_role("button", name="Ask", exact=True), page.locator(".answer")
    expect(send).to_be_enabled(timeout=20_000)
    count = page.locator("figure").count()
    assert count == 24, count
    if first:
        box.press("Enter")
        assert answers.count() == 0  # an empty question is not sent
        streamed = page.evaluate_handle("""() => { const seen = []; new MutationObserver(() => {
            const a = [...document.querySelectorAll('.answer p')].at(-1); if (a) seen.push(a.textContent.length); })
            .observe(document.querySelector('#talk'), {childList: true, subtree: true, characterData: true}); return seen; }""")
        box.fill(QUESTION)
        box.press("Enter")
        expect(send).to_be_disabled()
        expect(answers.nth(0).locator(".pages button").first).to_be_visible(timeout=60_000)
        assert re.search(r"\b85\b|eighty-five", answers.nth(0).inner_text(), re.IGNORECASE), answers.nth(0).inner_text()
        assert len(set(streamed.json_value())) > 3, "the answer did not come bit by bit"
        box.fill(FOLLOW_UP)
        send.click()
        expect(answers.nth(1).locator(".pages button").first).to_be_visible(timeout=60_000)
    else:  # the conversation is still there for a page loaded later
        expect(answers).to_have_count(2)
    turns = page.evaluate("async () => (await fetch('turns')).json()")
    assert [t["question"] for t in turns] == [QUESTION, FOLLOW_UP]
    assert 5 in turns[0]["pages"] and {7, 8} & set(turns[1]["pages"]), turns  # where the development set says the answers are
    pressed = 0
    for i, t in enumerate(turns):
        buttons = answers.nth(i).locator(".pages button")
        assert [int(x) for x in buttons.all_inner_texts()] == t["pages"]
        for k, n in enumerate(t["pages"]):
            buttons.nth(k).click()
            picture = page.locator(f"#page-{n} img")
            page.wait_for_function("n => { const i = document.querySelector(`#page-${n} img`); return i.complete && i.naturalHeight === 2000; }",
                                   arg=n, timeout=20_000)
            expect(picture).to_be_in_viewport()
            source = picture.evaluate("i => i.currentSrc")
            assert source == f"{url}page/{n}" and page.request.get(source).body() == pdf_page_png(PDF, n), f"page {n} shows another picture"
            page.wait_for_load_state("networkidle")
            end = page.evaluate("() => { const d = document.getElementById('document'); return d.scrollTop + d.clientHeight >= d.scrollHeight - 2; }")
            assert end or abs(page.evaluate(TOP, n)) < 3, (n, page.evaluate(TOP, n))
            assert page.locator(".shown").evaluate_all("x => x.map(e => e.id)") == [f"page-{n}"]
            pressed += 1
    assert all(u.startswith((url, "data:")) for u in asked), "something was asked of another address"
    assert not problems, problems
    if shots:
        page.screenshot(path=shots / f"{name}.png")
        page.set_viewport_size({"width": 390, "height": 800})
        page.emulate_media(color_scheme="dark")
        expect(box).to_be_in_viewport()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "wider than a narrow window"
        page.screenshot(path=shots / f"{name}-narrow-dark.png")
    return pressed


@contextmanager
def running(pdf: Path, *flags: str):
    """The real command for one PDF: gives (process, address), and stops it at the end."""
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a background job ignores Ctrl-C, and so would the app
    app = subprocess.Popen([sys.executable, "-m", "ibeto", "--pdf", str(pdf), "--web", *flags], stdout=subprocess.PIPE, text=True,
                           env={**os.environ, "BROWSER": "true"})  # `true` instead of the user's browser
    late = threading.Timer(90, app.kill)
    late.start()
    try:
        url = next((x.split()[1] for x in app.stdout if x.startswith("Open: ")), None)
        assert url, "the app did not start"
        late.cancel()
        yield app, url
    finally:
        late.cancel()
        if app.poll() is None:
            app.send_signal(signal.SIGINT)
            app.wait(20)


def two_tabs_and_microphone(p):
    """Needs --voice: a second tab shows what was asked in the first; the microphone closes when the page goes out of view, also
    during a hold; a recording that is too long is said to be so."""
    with running(PDF, "--voice") as (_, url):
        browser = p.chromium.launch(timeout=20_000, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
        context = browser.new_context()
        a, b = context.new_page(), context.new_page()
        for x in (a, b):
            x.goto(url)
            expect(x.locator("#hold")).to_be_enabled(timeout=20_000)
        a.get_by_label("Your question").fill(QUESTION)
        a.get_by_label("Your question").press("Enter")
        expect(a.locator(".answer .pages button").first).to_be_visible(timeout=60_000)
        assert b.locator(".answer").count() == 0
        b.evaluate("() => { dispatchEvent(new Event('focus')); }")
        expect(b.locator(".question")).to_have_text([QUESTION])
        expect(b.locator(".answer .pages button").first).to_be_visible()
        a.evaluate("() => { dispatchEvent(new Event('focus')); }")
        a.wait_for_timeout(300)
        expect(a.locator(".question")).to_have_count(1)  # nothing twice
        b.wait_for_function("() => mic?.flowing", timeout=20_000)
        b.evaluate("() => { window.track = mic.stream.getTracks()[0]; }")
        b.locator("#hold").hover()
        b.mouse.down()
        expect(b.locator("#hold")).to_have_text("Listening…")
        b.route("**/listen", lambda r: r.fulfill(status=413))
        b.wait_for_timeout(500)
        b.evaluate("() => { Object.defineProperty(document, 'hidden', {value: true, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); }")
        assert b.evaluate("track.readyState") == "live"  # still held
        b.mouse.up()
        b.wait_for_function("() => track.readyState === 'ended' && mic === null", timeout=5_000)
        expect(b.locator("#notice")).to_contain_text("too long")
        expect(b.locator("#hold")).to_be_enabled()
        browser.close()
    print("two tabs, microphone out of view, too long a recording: ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--browsers", nargs="+", default=["chromium", "webkit"])
    ap.add_argument("--shots", type=Path)
    a = ap.parse_args()
    with sync_playwright() as p:
        two_tabs_and_microphone(p)
    with running(PDF) as (app, url), sync_playwright() as p:
        for i, name in enumerate(a.browsers):
            browser = getattr(p, name).launch(timeout=20_000)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            print(f"{name} {browser.version}: ok, {drive(page, url, a.shots, name, i == 0)} page buttons pressed", flush=True)
            last = page.evaluate("async () => (await fetch('turns')).json()")
            if i == len(a.browsers) - 1:
                app.send_signal(signal.SIGINT)
                assert app.wait(20) == 0
                page.get_by_label("Your question").fill("Still there?")
                page.get_by_label("Your question").press("Enter")
                expect(page.locator(".error")).to_contain_text("No connection")
            browser.close()
    print("app stopped with Ctrl-C; the page says so")
    print(json.dumps(last, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
