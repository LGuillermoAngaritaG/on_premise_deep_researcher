"""The cases of exam/truth.py with the worst second look: a model that says yes to everything."""
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parent.parent / "exam"))
from truth import CASES, ask, right

ONLY_A_MODEL_CAN_SEE = {"later: asked to go or gone", "later: hurt or dead", "last: two facts joined into one", "last: a plan told as done",
                        "last: an opinion told as a fact", "last: a part became the whole"}


@pytest.mark.parametrize("name", [c for c in CASES if c not in ONLY_A_MODEL_CAN_SEE])
def test_a_sentence_looks_proven_only_when_it_is(name, tmp_path):
    got = ask(name, tmp_path)
    assert right(name, got), got


def test_an_old_report_keeps_its_words_when_the_page_changes(tmp_path):
    from deep_researcher.store import Store
    ask("a page that changed its text", tmp_path)
    store = Store(tmp_path / "a-page-that-changed-its-text.db")
    new, old = store.runs()
    quotes = [" ".join(e["quote"] for e in store.items(r["id"], "evidence")) for r in (old, new)]
    assert "3 euros" in quotes[0] and "7 euros" not in quotes[0]
    assert "7 euros" in quotes[1] and "3 euros" not in quotes[1]


def test_a_file_made_before_jokes_were_known_still_opens(tmp_path):
    import sqlite3

    from deep_researcher.store import SCHEMA, Store
    db = sqlite3.connect(tmp_path / "old.db")
    db.executescript(SCHEMA.replace(", joke INTEGER NOT NULL DEFAULT 0", ""))
    db.execute("INSERT INTO pages VALUES('p','u','s','t','','words',0,1,'web',0)")
    db.commit()
    db.close()
    assert Store(tmp_path / "old.db").page("p")["joke"] == 0
