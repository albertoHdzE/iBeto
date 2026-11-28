"""The fine-tune's training data: facts come from the pack, held-out sets do not leak
(llm-finetuning/PREREGISTRATION.md, rule 1)."""

import json
import os
import random
import sqlite3
from pathlib import Path

import pytest

from ibeto.finetune import sft_data as S
from ibeto.packs.lookup import open_pack

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "mobile" / "__tests__" / "fixtures" / "pack_golden.sqlite"
DATA = Path(os.environ.get("IBETO_SFT", "~/ibeto-data/sft/de")).expanduser()


@pytest.fixture(scope="module")
def con():
    return open_pack(str(FIXTURE))


def test_facts_are_the_packs(con):
    n = S.noun_fact(con, "Haus")
    assert (n.gender, n.plural) == ("n", "Häuser")
    v = S.verb_fact(con, "sehen")
    assert (v.aux, v.participle) == ("haben", "gesehen")
    assert S.verb_fact(con, "landen") is None          # "haben or sein": ambiguous, never taught


def test_examples_state_the_fact_and_carry_it(con):
    rng = random.Random(0)
    for e in S.noun_examples(con, "SYS", S.noun_fact(con, "Haus"), rng):
        system, user, answer = (m["content"] for m in e["messages"])
        assert "\nHaus — noun" in system                 # the fact is in the prompt
        if e["meta"]["kind"] in ("gender", "gender_premise"):
            assert "das Haus" in answer and "der Haus" not in answer and "die Haus" not in answer


def test_leakage_catches_words_and_ngrams():
    ex = [{"messages": [{"content": "s"}, {"content": "Is Haus der, die or das?"}, {"content": "das Haus"}]},
          {"messages": [{"content": "s"}, {"content": "What is the grammatical gender of the German noun Tisch"},
                        {"content": "der Tisch"}]},
          {"messages": [{"content": "Haus in the facts is fine"}, {"content": "Is Baum der?"}, {"content": "der Baum"}]}]
    bad = S.leakage(ex, {"haus"}, ['What is the grammatical gender of the German noun "Brot"? One sentence.'])
    assert [b.split(":")[0] for b in bad] == ["0", "1"]


def test_split_is_by_word():
    ex = [{"meta": {"word": w}} for w in "abcdefghijklmnopqrst" for _ in range(3)]
    train, valid = S.split(ex, 0.2)
    assert valid and not {e["meta"]["word"] for e in train} & {e["meta"]["word"] for e in valid}


@pytest.mark.skipif(not (DATA / "train.jsonl").exists(), reason="training data not generated")
def test_generated_data_matches_pack_and_does_not_leak():
    """On the real generated files: recheck every gender answer against the entry table directly
    (independent of noun_fact), and rerun the leakage check with the held-out sets."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("mk", ROOT / "scripts" / "make_sft_data.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    words, prompts, _ = mk.heldout()
    rows = [json.loads(x) for f in ("train", "valid") for x in open(DATA / f"{f}.jsonl", encoding="utf-8")]
    assert not S.leakage(rows, words, prompts)
    pack = Path(os.environ.get("IBETO_PACK", "~/ibeto-data/packs/de.pack.sqlite")).expanduser()
    if not pack.exists():
        pytest.skip("pack not present")
    db = sqlite3.connect(pack)
    for e in rows:
        w = e["meta"]["word"]
        if e["meta"]["kind"] == "gender":
            gs = {g for (g,) in db.execute("SELECT gender FROM entry WHERE word=? AND pos='noun' AND rank<2", (w,))}
            art = S.ART[gs.pop()] if len(gs) == 1 else None
            assert art and f"{art} {w}".lower() in e["messages"][2]["content"].lower(), w
        if e["meta"]["kind"] in ("plural", "aux", "aux_premise"):
            key = "plural" if e["meta"]["kind"] == "plural" else "Perfekt auxiliary"
            pos = "noun" if key == "plural" else "verb"
            vals = {S._key(g, key) for (g,) in db.execute(
                "SELECT grammar FROM entry WHERE word=? AND pos=? AND rank<2", (w, pos))}
            assert len(vals) == 1 and f" {vals.pop()}" in e["messages"][2]["content"], w
