"""Check a phone/simulator transcript against its test script: actions, identity and expected results.

    python3 scripts/phone/check_transcript.py SCRIPT.json TRANSCRIPT.json

Identity (review 2026-12-14 F5/F8): the transcript must carry the script's runId (when the script has one), the
expected pack (script "pack_sha256", else the app catalog's German pack), the prompts in ibeto/prompts/, and, when
the model ran, a model file of the catalog's size measured on the device.

Step expectations ("expect"), all read from the app's replies only, never from the learner's own message:
    route         exact route the app took
    text          a string, or a list of strings of which one must appear
    notText       a string or list of strings, none of which may appear
    reading       a local grammar reading was loaded
    generation    the model generated a non-empty reply at a measured speed
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT_FILES = {"SYSTEM_PROMPT": "assistant.md", "REPLY_LANGUAGE_PROMPT": "reply_language.md",
                "LESSON_PROMPT": "lesson.md", "TOPIC_PROMPT": "topic.md",
                "FRENCH_PRACTICE_PROMPT": "french_practice.md"}


def catalog():
    """The German pack sha and model size the app ships (mobile/src/models.ts: first PACK, first MODEL)."""
    src = (ROOT / "mobile/src/models.ts").read_text()
    pack = re.search(r"lang: 'de',.*?sha256: '([0-9a-f]{64})'", src, re.S).group(1)
    model_bytes = int(re.search(r"bytes: (\d+)", src).group(1))
    return pack, model_bytes


def _any(x):
    return [x] if isinstance(x, str) else list(x)


def verify(script, run):
    if run["name"] != script["name"] or run["done"] != run["total"] or run["done"] != len(script["steps"]):
        raise ValueError("Script name or completed step count differs")
    if script.get("runId") and run.get("runId") != script["runId"]:
        raise ValueError(f"Transcript runId {run.get('runId')!r} is not this run's {script['runId']!r}")
    about = run.get("about") or {}
    pack_sha, model_bytes = catalog()
    want_pack = script.get("pack_sha256", pack_sha)
    if about.get("pack_sha256") != want_pack:
        raise ValueError(f"Pack {about.get('pack_sha256')!r} is not the expected {want_pack!r}")
    prompts = about.get("prompts") or {}
    if not prompts:
        raise ValueError("Transcript records no prompts")
    for name, text in prompts.items():
        if text.strip() != (ROOT / "ibeto/prompts" / PROMPT_FILES[name]).read_text().strip():
            raise ValueError(f"{name} on the device differs from ibeto/prompts/{PROMPT_FILES[name]}")
    generated = False
    for index, (step, row) in enumerate(zip(script["steps"], run["log"], strict=True)):
        if row["i"] != index or row["step"] != step:
            raise ValueError(f"Step {index + 1} did not match the requested action")
        replies = " \n".join(m["content"] for m in row.get("new", []) if m.get("role") != "user")
        checks = step.get("expect", {})
        if "route" in checks and row.get("route") != checks["route"]:
            raise ValueError(f"Step {index + 1}: expected {checks['route']}, got {row.get('route')}")
        if "text" in checks and not any(t in replies for t in _any(checks["text"])):
            raise ValueError(f"Step {index + 1}: none of {_any(checks['text'])!r} in the reply")
        for t in _any(checks.get("notText", [])):
            if t in replies:
                raise ValueError(f"Step {index + 1}: the reply contains {t!r}")
        if checks.get("reading") and not (row.get("noteId") and row.get("sections", 0) > 0):
            raise ValueError(f"Step {index + 1}: no local reading loaded")
        if checks.get("generation") and not ((row.get("raw") or "").strip() and replies.strip()
                                             and (row.get("tokens_per_s") or 0) > 0):
            raise ValueError(f"Step {index + 1}: no measured local generation")
        generated = generated or bool(row.get("tokens_per_s"))
    if generated and about.get("model_bytes_on_device") != model_bytes:
        raise ValueError(f"Model on the device has {about.get('model_bytes_on_device')!r} bytes, "
                         f"the catalog's has {model_bytes}")


if __name__ == "__main__":
    verify(*(json.loads(Path(arg).read_text()) for arg in sys.argv[1:]))
    print("transcript checks passed")
