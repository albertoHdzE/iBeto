"""Judge rubric wiring (scripts/bench_correctness.py) with a fake backend. These tests establish
routing, prompt construction, provenance and parsing; they say nothing about how accurate a real
judge is under either rubric."""

import subprocess
from pathlib import Path
import sys

import pytest

from ibeto.eval.runs import REPO, load_bench

B = load_bench()


class Fake:
    """Scripted judge: answer text -> judge output."""
    def __init__(self, script, default="PASS - ok"):
        self.script, self.default, self.seen = script, default, []

    def stream(self, messages):
        self.seen.append(messages)
        answer = messages[1]["content"].split("\nANSWER: ", 1)[1]
        yield self.script.get(answer, self.default)


V2_OK = "VERDICT=PASS; TASK=yes; FACTS=yes; CORRECTION=n/a; LANGUAGE=match; REASON=fine"
V2_BAD = "VERDICT=FAIL; TASK=no; FACTS=yes; CORRECTION=n/a; LANGUAGE=match; REASON=no case given"


def test_legacy_rubric_and_parsing_are_unchanged():
    assert "Omissions, style, length and romanization do not matter." in B.RUBRICS["legacy-v1"]
    assert B.RUBRICS["legacy-v1"] is B.JUDGE_SYSTEM
    msgs = B.judge_prompt(B.PROMPT["gift_de"], B.REF["gift_de"], "poison")
    assert msgs[0]["content"] == B.JUDGE_SYSTEM
    assert msgs[1]["content"] == f"QUESTION: {B.PROMPT['gift_de']}\nREFERENCE: {B.REF['gift_de']}\nANSWER: poison"
    be = Fake({"a": "**PASS** - right", "b": "FAIL - wrong", "c": "I think it is fine"})
    assert [B.judge_one(be, "gift_de", x)[0] for x in "abc"] == ["PASS", "FAIL", "UNPARSED"]


V2_SENT_OK = V2_OK.replace("CORRECTION=n/a", "CORRECTION=yes")


def test_task_v2_parsing_refuses_unparsed_and_inconsistent():
    assert B.parse_task_v2(V2_OK)[0] == "PASS"
    assert B.parse_task_v2(V2_BAD)[0] == "FAIL"
    # attacks found by the independent review (2026-11-28)
    template = "VERDICT=PASS|FAIL; TASK=yes|no; FACTS=yes|no; CORRECTION=yes|no|n/a; LANGUAGE=match|mismatch; REASON=x"
    assert B.parse_task_v2(template)[0] == "UNPARSED"                       # echoed template
    assert B.parse_task_v2(V2_OK + "\n" + V2_BAD)[0] == "UNPARSED"           # two judgment lines
    assert B.parse_task_v2(V2_OK, sentence_task=True)[0] == "UNPARSED"       # n/a on a sentence request
    assert B.parse_task_v2(V2_BAD, sentence_task=True)[0] == "FAIL"          # n/a + FAIL: no correction offered
    assert B.parse_task_v2(V2_BAD.replace("FACTS=yes", "FACTS=n/a"))[0] == "FAIL"    # empty answer
    assert B.parse_task_v2(V2_OK.replace("FACTS=yes", "FACTS=n/a"))[0] == "UNPARSED"  # never a PASS
    for extra in ("\nActually FAIL: wrong", "\nVERDICT: FAIL", "\nVerdict=FAIL"):           # second full review
        assert B.parse_task_v2(V2_OK + extra)[0] == "UNPARSED"
    assert B.parse_task_v2(V2_OK.replace("REASON=fine", "REASON=fine VERDICT=FAIL"))[0] == "UNPARSED"
    assert B.parse_task_v2(V2_OK.replace("REASON=fine", "REASON=would fail"))[0] == "UNPARSED"
    assert B.parse_task_v2(V2_SENT_OK, sentence_task=False)[0] == "UNPARSED"  # yes on a non-sentence request
    assert B.parse_task_v2(V2_SENT_OK, sentence_task=False)[0] == "UNPARSED"
    assert B.parse_task_v2(V2_SENT_OK, sentence_task=True)[0] == "PASS"
    assert B.parse_task_v2("**" + V2_OK + "**")[0] == "PASS"                 # markdown emphasis tolerated
    assert B.parse_task_v2("Sure!\n" + V2_OK)[0] == "UNPARSED"                # one line only (2026-11-29)
    assert B.parse_task_v2("PASS - looks right")[0] == "UNPARSED"
    # a PASS whose own fields say the task was not done is not a pass
    assert B.parse_task_v2(V2_OK.replace("TASK=yes", "TASK=no"))[0] == "UNPARSED"
    assert B.parse_task_v2(V2_OK.replace("CORRECTION=n/a", "CORRECTION=maybe"))[0] == "UNPARSED"


def test_task_v2_pass_with_na_counts_only_on_an_already_correct_sentence():
    # §23a finding 1: the judge writes PASS + CORRECTION=n/a when an answer confirms a correct sentence
    ok = B.parse_task_v2(V2_OK, sentence_task=True, sentence_correct=True)
    assert ok[0] == "PASS" and ok[1]["correction"] == "yes" and "already-correct" in ok[1]["note"]
    assert B.parse_task_v2(V2_OK, sentence_task=True, sentence_correct=False)[0] == "UNPARSED"   # wrong sentence
    assert B.parse_task_v2(V2_OK, sentence_task=True, sentence_correct=None)[0] == "UNPARSED"    # unknown
    assert B.parse_task_v2(V2_OK, sentence_task=False, sentence_correct=True)[0] == "PASS"       # not a sentence task
    assert B.parse_task_v2(V2_BAD, sentence_task=True, sentence_correct=True)[0] == "FAIL"
    # the PASS must still agree with its own fields
    assert B.parse_task_v2(V2_OK.replace("FACTS=yes", "FACTS=no"), True, True)[0] == "UNPARSED"
    # the item flag comes from the reference text, and it is not empty
    assert len(B.CORRECT_SENTENCES) >= 36 and B.CORRECT_SENTENCES < B.SENTENCE_TASKS
    assert all(B.REF[t].startswith("Correct:") for t in B.CORRECT_SENTENCES)
    be = Fake({"a": V2_OK})
    assert B.judge_one(be, sorted(B.CORRECT_SENTENCES)[0], "a", "task-v2")[0] == "PASS"
    assert B.judge_one(be, sorted(B.SENTENCE_TASKS - B.CORRECT_SENTENCES)[0], "a", "task-v2")[0] == "UNPARSED"


def test_language_policy():
    mismatch = V2_OK.replace("LANGUAGE=match", "LANGUAGE=mismatch")
    be = Fake({"x": mismatch})
    assert B.judge_one(be, "gift_de", "x", "task-v2", language_policy="reported")[0] == "PASS"
    assert B.judge_one(be, "gift_de", "x", "task-v2", language_policy="required")[0] == "FAIL"
    assert be.seen[0][0]["content"] == B.JUDGE_SYSTEM_TASK_V2


def _controls_script(rubric):
    items, _ = B.controls_for(rubric)
    if rubric == "legacy-v1":
        return {c["answer"]: f"{c['label']} - scripted" for c in items}
    ok = {True: V2_SENT_OK, False: V2_OK}
    bad = {True: V2_BAD.replace("CORRECTION=n/a", "CORRECTION=no"), False: V2_BAD}
    return {c["answer"]: (ok if c["label"] == "PASS" else bad)[c["task"] == "sentence"] for c in items}


def test_grade_records_provenance_and_never_passes_unparsed():
    script = _controls_script("task-v2") | {"good": V2_OK, "mute": "no idea", "bad": V2_BAD}
    results = {"m": {"traps": {"gift_de": {"answers": ["good", "mute", "bad"]}}}}
    assert B.grade(results, "fake-judge", 3, None, True, "task-v2", be=Fake(script))
    r = results["m"]
    assert [v[0] for v in r["traps"]["gift_de"]["judge"]] == ["PASS", "UNPARSED", "FAIL"]
    assert r["judged"] == "1/3" and r["judge_unparsed"] == 1 and r["invalid_for_confirmatory"]
    rid = r["judge_rubric"]
    assert rid["version"] == "task-v2" and rid["sha256"] == B._sha(B.JUDGE_SYSTEM_TASK_V2)
    assert rid["controls"]["id"].startswith("task-v2-dev-controls") and "PROPOSED" in rid["controls"]["provenance"]


def test_judge_missing_the_control_bar_grades_nothing():
    script = _controls_script("task-v2")
    first = B.controls_for("task-v2")[0][0]
    script[first["answer"]] = "garbled"            # one unparsed control = one miss
    results = {"m": {"traps": {"gift_de": {"answers": ["x"]}}}}
    assert B.grade(results, "fake-judge", 1, None, True, "task-v2", be=Fake(script)) is False
    assert "judge" not in results["m"]["traps"]["gift_de"]


def test_legacy_grade_keeps_the_historical_result_shape():
    script = _controls_script("legacy-v1") | {"y": "PASS - ok"}
    results = {"m": {"traps": {"gift_de": {"answers": ["y"]}}}}
    assert B.grade(results, "fake-judge", 1, None, True, be=Fake(script))
    assert "judge_rubric" not in results["m"] and results["m"]["judge_controls"] == "16/16"


@pytest.mark.parametrize("args, msg", [
    (["--regrade", "scripts/heldout_de4.json", "--judge", "j", "--out", "scripts/heldout_de4.json"], "NEW --out"),
    (["--regrade", "scripts/heldout_de4.json", "--judge", "j", "--out", "docs/research/data/ft1_traps_2026-11-28.json"],
     "NEW --out"),
    (["--models", "m", "--language-policy", "required"], "task-v2 only"),
    (["--models", "m", "--rubric", "nope"], "invalid choice"),
])
def test_cli_routing_refuses_unsafe_combinations(args, msg):
    out = subprocess.run([sys.executable, str(REPO / "scripts" / "bench_correctness.py"), *args],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 2 and msg in out.stderr


def test_ask_still_routes_facts_into_the_system_prompt():
    """Guards the generation path (B.ask is only exercised by real model runs otherwise)."""
    class Echo:
        def stream(self, messages):
            self.messages = messages
            yield "ok"
    be = Echo()
    assert B.ask(be, "q", None, "SYS") == "ok" and be.messages[0]["content"] == "SYS"
    assert B.score("Gift means poison", ["poison"], []) is True


def test_ask_records_exactly_the_facts_it_sent():
    from ibeto.packs.lookup import open_pack

    class Echo:
        def stream(self, messages):
            self.messages = messages
            yield "ok"
    con = open_pack(str(Path(__file__).resolve().parents[1] / "mobile" / "__tests__" / "fixtures" / "pack_golden_v2.sqlite"))
    be, sent = Echo(), []
    prompt = 'What is the grammatical gender of the German noun "Haus"? One sentence.'
    for words in (None, ["Haus"], []):
        B.ask(be, prompt, con, "SYS", "system", words, sent)
        assert be.messages[0]["content"] == ("SYS\n\n" + sent[-1] if sent[-1] else "SYS")
    assert len(sent) == 3 and sent[0] and sent[2] != sent[0]
