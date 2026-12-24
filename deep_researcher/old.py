"""Brings reports of the first version (PostgreSQL in Docker) into the new file. The README has the command that takes them out.

The old version did not keep the words of its sources, so every old sentence stands on nothing here. That is the truth.
"""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from .engine import tidy
from .store import Store
from .text import lines

WHY = "This sentence comes from the old version, which did not keep the words of its sources."
SOURCES = re.compile(r"references?|sources?|bibliography|referencias|fuentes|bibliografía", re.I)


def bring(store: Store, file: Path) -> tuple[int, int]:
    """Each line of the file is one report in JSON. Returns how many are new and how many were already here."""
    new = known = 0
    for n, row in enumerate(file.read_text("utf-8").splitlines(), 1):
        if not row.strip():
            continue
        try:
            old = json.loads(row)
            text = str(old["report"] or "")
        except (ValueError, KeyError, TypeError):
            raise ValueError(f"Line {n} of {file} is not a report. Use the command from the README to make this file.") from None
        run = "o" + hashlib.sha1(text.encode()).hexdigest()[:9]
        if store.exists(run):
            known += 1
        elif text.strip():
            _save(store, run, old, text)
            new += 1
    return new, known


def _save(store: Store, run: str, old: dict, text: str):
    parts = [["Report", []]]
    for row in text.splitlines():
        heading = re.match(r"\s*#{1,6}\s+(.+)|\s*\*\*([^*]+)\*\*:?\s*$", row)
        if heading:
            parts.append([tidy(heading[1] or heading[2], 120), []])
        elif re.search(r"\w", row):
            parts[-1][1].append(re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", row).strip())
    parts = [(title, rows) for title, rows in parts if rows]
    sources = [tidy(r, 300, links=True) for title, rows in parts if SOURCES.fullmatch(title.strip(": ")) for r in rows]
    parts = [(title, rows) for title, rows in parts if not SOURCES.fullmatch(title.strip(": "))]
    try:
        created = datetime.fromisoformat(str(old.get("created"))).timestamp()
    except ValueError:
        created = datetime.now().timestamp()
    question = tidy(old.get("question") or parts[0][0] if parts else "Old report", 2000)
    store.add_run(run, created, question=question, state="done", reason="", web=False, files=[], old=True, old_sources=sources)
    for i, (title, rows) in enumerate(parts, 1):
        store.put(run, "question", f"q{i}", order=i, title=title, ask=title, searches=[], state="done")
        said = [tidy(line.text, links=True) for r in rows for line in lines(r)]
        for j, s in enumerate(s for s in said if len(s) > 2):
            store.put(run, "sentence", f"q{i}-{j}", part=f"q{i}", order=j, text=s, evidence=[], state="none", legs=0, why=[WHY], conflict="", removed=False)
