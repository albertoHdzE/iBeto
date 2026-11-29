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


# --- data v2: morphology, number, coverage gate (synthetic fixture, no local pack) -------------
def _k(word, pos, head, senses, forms=()):
    return json.dumps({"word": word, "pos": pos, "lang_code": "de",
                       "head_templates": [{"expansion": head}] if head else [],
                       "senses": [{"glosses": [g], "tags": t} for g, t in senses],
                       "forms": [{"form": f, "tags": t} for f, t in forms]})


def _fixture_pack(tmp_path, n_nouns=240, n_verbs=150, participles=True, v1=False):
    from ibeto.packs.build import create, add_dictionary
    lines = [
        _k("Student", "noun", "Student m (weak, genitive Studenten, plural Studenten)", [("student", ["masculine"])]),
        _k("Studenten", "noun", None, [("accusative singular of Student", ["form-of", "accusative", "singular"]),
                                       ("nominative plural of Student", ["form-of", "nominative", "plural"])]),
        _k("Bauer", "noun", "Bauer m (mixed, genitive Bauern, plural Bauern)", [("farmer", ["masculine"])],
           [("Baur", ["accusative", "singular", "dialectal"])]),       # two source forms: ambiguous
        _k("Bauern", "noun", None, [("accusative singular of Bauer", ["form-of", "accusative", "singular"])]),
        _k("Typ", "noun", "Typ m (genitive Typs, plural Typen)", [("guy", ["masculine"])]),
        _k("Wecker", "noun", "Wecker m (strong, genitive Weckers, plural Wecker)", [("alarm clock", ["masculine"])]),
        _k("Westen", "noun", "Westen m (strong, genitive Westens, no plural)", [("west", ["masculine"])]),
        _k("Weste", "noun", "Weste f (genitive Weste, plural Westen)", [("vest", ["feminine"])]),
        _k("Lampe", "noun", "Lampe f (genitive Lampe, plural Lampen)", [("lamp", ["feminine"])]),
    ]
    for i in range(n_nouns):
        w = "Ding" + "".join("abcdefghij"[int(d)] for d in f"{i:03d}")
        g = "mfn"[i % 3]
        lines.append(_k(w, "noun", f"{w} {g} ({'strong, ' if g == 'm' else ''}genitive {w}s, plural {w}e)",
                        [("thing", [{"m": "masculine", "f": "feminine", "n": "neuter"}[g]])]))
    for i in range(n_verbs):
        s = "".join("abcdefghij"[int(d)] for d in f"{i:03d}")
        v, pp = f"lauf{s}en", f"gelauf{s}en"
        lines.append(_k(v, "verb", f"{v} (class 7 strong, past participle {pp}, auxiliary sein)",
                        [("to run", ["intransitive"])]))
        if participles:
            lines.append(_k(pp, "verb", None, [(f"past participle of {v}", ["form-of", "participle", "past"])]))
    lines.append(_k("machen", "verb", "machen (weak, past participle gemacht, auxiliary haben)", [("to make", ["transitive"])]))
    out = tmp_path / "fx.pack.sqlite"
    con = create(out, "de")
    add_dictionary(con, lines, "de")
    if v1:      # the published pack's config: no retrieval v2
        cfg = json.loads(con.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])
        for k in ("retrieval", "max_facts", "unquoted_pos", "name_cues", "cue_words"):
            cfg.pop(k)
        con.execute("UPDATE meta SET value=? WHERE key='grounding'", (json.dumps(cfg),))
    con.commit()
    con.close()
    nouns = [json.loads(x)["word"] for x in lines if json.loads(x)["pos"] == "noun" and json.loads(x)["head_templates"]]
    verbs = [json.loads(x)["word"] for x in lines if json.loads(x)["pos"] == "verb" and json.loads(x)["head_templates"]]
    return open_pack(str(out)), (list(dict.fromkeys(nouns)), verbs)


def test_weak_and_missing_and_ambiguous_accusatives(tmp_path):
    con, _ = _fixture_pack(tmp_path, 0, 0)
    assert S.accusative_singular(con, S.noun_fact(con, "Student")) == ("Studenten", "form-of entry")
    assert S.accusative_singular(con, S.noun_fact(con, "Wecker"))[0] == "Wecker"           # strong label
    assert S.accusative_singular(con, S.noun_fact(con, "Lampe"))[0] == "Lampe"             # feminine identity
    assert S.accusative_singular(con, S.noun_fact(con, "Typ")) == (None, "masculine accusative not source-backed")
    assert S.accusative_singular(con, S.noun_fact(con, "Bauer")) == (None, "ambiguous accusative singular")


def test_wrong_sentences_are_never_grammatical_plurals(tmp_path):
    from ibeto.eval import audit as AU
    con, _ = _fixture_pack(tmp_path, 0, 0)
    assert S.is_plural_form(con, "Westen")      # another lemma's plural (die Weste)
    assert S.is_plural_form(con, "Studenten") and S.is_plural_form(con, "Wecker")
    assert not S.is_plural_form(con, "Lampe")
    out = []
    for seed in range(60):
        for w in ("Student", "Wecker", "Westen"):
            e = S.noun_sentence(con, "SYS", S.noun_fact(con, w), random.Random(seed))
            if e and e["meta"]["status"] == "error":
                out.append(e)
    sents = [e["messages"][1]["content"] for e in out if e["meta"]["frame"] == "acc"]
    assert sents and not any("die Studenten" in x or "die Wecker" in x or "die Westen" in x for x in sents)
    assert any("Ich finde den Studenten gut" in e["messages"][2]["content"] for e in out)
    assert not AU.grammatical_wrong_sentences(out) and not AU.suspect_accusatives(out)


def _run(con, words, level):
    import importlib.util
    spec = importlib.util.spec_from_file_location("mk", ROOT / "scripts" / "make_sft_data.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    # the synthetic verbs stand in for reviewer-approved ones (real approvals: reviewed_verb_frames.json)
    return mk.run(con, "SYS", set(), ["no held-out prompt here at all"], level, words=words,
                  approved=set(words[1]))


def test_missing_auxiliary_sentences_fail_the_gate(tmp_path):
    """The data-v1 defect: verb sentences lost in the grounding filter. With v1 retrieval the
    participle never reaches the facts; the gate must stop the build, naming the empty cells."""
    from ibeto.finetune import coverage
    con, words = _fixture_pack(tmp_path, v1=True)
    res = _run(con, words, "smoke")
    rep = res["coverage"]
    assert not rep["ok"]
    empty = {f["cell"] for f in rep["failures"] if f["empty"]}
    assert {f"verb_aux|{lang}|{s}" for lang in ("en", "de") for s in ("error", "correct")} <= empty
    assert any(r["stage"] == "grounding" and r["cell"].startswith("verb_aux") for r in res["ledger"]["rejected"])
    assert "EMPTY" in coverage.explain(rep)


def test_complete_fixture_end_to_end(tmp_path):
    con, words = _fixture_pack(tmp_path)
    res = _run(con, words, "smoke")
    assert res["coverage"]["ok"], res["coverage"]["failures"]
    assert {e["meta"]["word"] for e in res["train"]}.isdisjoint({e["meta"]["word"] for e in res["valid"]})
    verb = [e for e in res["train"] if e["meta"]["family"] == "verb_aux"]
    assert verb and all("— verb" in e["messages"][0]["content"] for e in verb)
    assert all(e["meta"]["review"] == "valency unverified" for e in verb)
    rej = {(r["stage"], r["reason"]) for r in res["ledger"]["rejected"]}
    assert ("valency", "haben verb: no source-backed object-free frame") in rej
    assert res["ledger"]["unreconciled"] == {}
    # the quality level is separate and stricter: a thinner fixture meets smoke but not quality
    q = _run(con, words, "quality")["coverage"]
    assert q["ok"] and q["minimums"] == {"train": 25, "valid": 3}
    con2, words2 = _fixture_pack(tmp_path / "thin", n_nouns=240, n_verbs=100)
    assert _run(con2, words2, "smoke")["coverage"]["ok"]
    thin = _run(con2, words2, "quality")["coverage"]
    assert not thin["ok"] and all(f["cell"].startswith("verb_aux") for f in thin["failures"])


def test_unapproved_verbs_go_to_review_not_to_data(tmp_path):
    """A verb that passes the tag screen still needs a German reviewer (begegnen passes the
    screen and is wrong in the frame): without approval, no verb sentence is produced and the
    gate names the empty cells; the candidates are listed for review."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("mk", ROOT / "scripts" / "make_sft_data.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    con, words = _fixture_pack(tmp_path)
    res = mk.run(con, "SYS", set(), ["no held-out prompt here at all"], "smoke", words=words, approved=set())
    assert not res["coverage"]["ok"]
    assert {f["cell"] for f in res["coverage"]["failures"] if f["empty"]} >= {"verb_aux|en|error", "verb_aux|de|correct"}
    assert len(res["ledger"]["review_queue"]) == 150 and res["ledger"]["unreconciled"] == {}
    assert S.approved_verbs() == set()          # the repository's review file approves nothing yet


def test_coverage_counts_content_not_labels():
    """Independent review: relabelled or duplicated examples must not satisfy the gate."""
    from ibeto.finetune import coverage
    def ex(fam, lang, status, user, kind, answer=None):
        answer = answer or {"sentence_right": "Yes, that sentence is correct.",
                            "sentence_wrong": 'Not quite. Correct is: "Wo ist das Haus?" (x).'}.get(kind, "a")
        return {"meta": {"family": fam, "lang": lang, "status": status, "kind": kind, "word": "Haus"},
                "messages": [{"content": "S"}, {"content": user}, {"content": answer}]}
    noun = 'Is this right? "Wo ist das Haus?"'
    fake = [ex("verb_aux", "en", "correct", noun, "sentence_right")] * 30
    rep = coverage.check(fake, fake, "smoke")
    assert not rep["ok"] and rep["label_mismatches"]
    dup = [ex("noun_article", "en", "correct", noun, "sentence_right")] * 30
    assert coverage.cells(dup)[0]["noun_article|en|correct"] == 1
    # second full review (2026-11-29): status, fact kind and empty prompts are read from the content
    wrong_as_right = [ex("noun_article", "en", "correct", f'Is this right? "Ich finde die Haus{i} gut."',
                         "sentence_right", 'Not quite. Correct is: "Ich finde das Haus gut." (x).') for i in range(30)]
    assert coverage.cells(wrong_as_right)[0]["noun_article|en|correct"] == 0
    plural_as_gender = [ex("gender", "en", "n/a", f"Plural of Haus{i}?", "gender", "The plural of Haus is die Häuser.")
                        for i in range(30)]
    assert coverage.cells(plural_as_gender)[0]["gender|en|n/a"] == 0
    blank = [ex("aux", "de", "n/a", " " * (i + 1), "aux", "gehen nimmt im Perfekt sein.") for i in range(30)]
    assert coverage.cells(blank)[0]["aux|de|n/a"] == 0
