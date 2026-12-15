"""The course registry (mobile/assets/packs.json) is wired end to end: the checks a maintainer runs after following
docs/content/ADD_A_COURSE.md. Every course has the fields the app reads; every bundled course has a builder, a
language in build.LANGS, a registered and checked source in SOURCES.md, pinned inputs, and a shipped pack whose meta
names the course and credits its source."""

import json
import re
import sqlite3
from pathlib import Path

import pytest

from ibeto.packs.build import LANGS
from ibeto.packs.bundled import BUILDERS, SHIPPED, bundled, recipe

ROOT = Path(__file__).resolve().parents[1]
LOCALES = {"English", "Spanish", "French", "Italian", "Portuguese"}
SOURCES = (ROOT / "docs/content/SOURCES.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("course", sorted(recipe()))
def test_every_course_has_what_the_app_reads(course):
    e = recipe()[course]
    assert e["lang"] == course
    assert e["delivery"] in ("download", "bundled")
    assert e["script"] in ("latin", "japanese")
    assert e["chat"] in ("grounded", "practice", "none")
    assert isinstance(e["preview"], bool)
    assert set(e["names"]) == LOCALES and all(e["names"].values())


@pytest.mark.parametrize("course", bundled())
def test_every_bundled_course_is_built_from_a_registered_pinned_source(course):
    e = recipe()[course]
    assert course in BUILDERS and course in LANGS
    inputs = BUILDERS[course][0]
    assert inputs.exists() and e["source"]["inputs"] == inputs.relative_to(ROOT).as_posix()
    name = LANGS[course]["name"]
    assert re.search(rf"^\| {name} \|.*\| ✅", SOURCES, re.MULTILINE), f"no checked {name} row in SOURCES.md"
    con = sqlite3.connect(f"file:{SHIPPED / e['file']}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        sources = con.execute("SELECT title, license FROM source").fetchall()
    finally:
        con.close()
    assert meta["lang"] == course and meta["format"] == "2"
    assert (meta.get("preview") == "1") == e["preview"]
    assert sources and all(lic and not re.search(r"\bN[CD]\b", lic) for _, lic in sources)


def test_ids_are_unique_and_german_stays_the_default_download():
    r = recipe()
    assert next(iter(r)) == "de" and r["de"]["delivery"] == "download" and r["de"]["chat"] == "grounded"
    assert len({e["file"] for e in r.values() if "file" in e}) == len([e for e in r.values() if "file" in e])
    assert json.loads((ROOT / "mobile/assets/packs.json").read_text(encoding="utf-8")) == r
