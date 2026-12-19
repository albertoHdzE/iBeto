"""One owner per pack-building concept: hashing and pinning (inputs.py), recording encoding (lesson_path.py) and
the staged build (build.py). Keyed on a fragment of each body, so a renamed copy is caught too."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OWNERS = {
    "hashlib.sha256(Path(path).read_bytes())": "ibeto/packs/inputs.py",
    "def sha256(": "ibeto/packs/inputs.py",
    "missing or changed since pinned": "ibeto/packs/inputs.py",
    '"sha256": sha256(raw / rel)': "ibeto/packs/inputs.py",
    '"-c:a", "aac"': "ibeto/packs/lesson_path.py",
    "INSERT INTO audio VALUES": "ibeto/packs/lesson_path.py",
    # a quote matched on a PDF page with line-end hyphens dropped (was francais_interactif.in_textbook only)
    '.replace("-", "") in page[1]': "ibeto/packs/lesson_path.py",
    "staged.replace(out)": "ibeto/packs/build.py",
    # H5P sets (Testez-vous!, Práctica individual) and their keyed blanks (was francais_interactif only)
    'page.index("H5PIntegration")': "ibeto/packs/h5p.py",
    're.finditer(r"\\*([^*]+)\\*"': "ibeto/packs/h5p.py",
    # an HTML fragment's visible text (was francais_interactif only)
    "def clean(fragment": "ibeto/packs/lesson_path.py",
}


def sources() -> list[Path]:
    files = [p for d in ("ibeto", "scripts") for p in (ROOT / d).rglob("*.py")]
    assert len(files) > 20, f"only {len(files)} files scanned"
    return files


@pytest.mark.parametrize("fragment", sorted(OWNERS))
def test_one_owner(fragment):
    found = sorted(str(p.relative_to(ROOT)) for p in sources() if fragment in p.read_text(encoding="utf-8"))
    assert found == [OWNERS[fragment]], f"{fragment!r} defined in {found}, owner is {OWNERS[fragment]}"
