"""One SQLite file holds everything: runs, finished steps, saved pages and settings."""
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .text import Page, passages

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL NOT NULL, deleted REAL);
CREATE TABLE IF NOT EXISTS items(run TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL, seq INTEGER NOT NULL,
  data TEXT NOT NULL, PRIMARY KEY(run, kind, id));
CREATE INDEX IF NOT EXISTS items_seq ON items(run, seq);
CREATE TABLE IF NOT EXISTS steps(run TEXT NOT NULL, key TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(run, key));
CREATE TABLE IF NOT EXISTS pages(id TEXT PRIMARY KEY, url TEXT NOT NULL, site TEXT NOT NULL, title TEXT NOT NULL,
  published TEXT NOT NULL, text TEXT NOT NULL, hidden_orders INTEGER NOT NULL, saved REAL NOT NULL,
  origin TEXT NOT NULL, shelf INTEGER NOT NULL DEFAULT 0, joke INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS addresses(key TEXT PRIMARY KEY, page TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(text, page UNINDEXED, first UNINDEXED, last UNINDEXED,
  tokenize='unicode61 remove_diacritics 2');
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))  # only the owner can read it
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;" + SCHEMA)
        if not any(c[1] == "joke" for c in self.db.execute("PRAGMA table_info(pages)")):  # a file made before this was known
            self.db.execute("ALTER TABLE pages ADD COLUMN joke INTEGER NOT NULL DEFAULT 0")
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.seq = self._one("SELECT COALESCE(MAX(seq), 0) FROM items")[0]

    def close(self):
        with self.lock:
            self.db.close()

    def _one(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchone()

    def _all(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    # settings
    def get(self, key, default=None):
        row = self._one("SELECT value FROM settings WHERE key=?", key)
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))

    # runs and the things on their page
    def new_run(self, question: str, **data) -> str:
        run = uuid.uuid4().hex[:10]
        self.add_run(run, time.time(), question=question, state="working", **data)
        return run

    def add_run(self, run: str, created: float, **data):
        with self.lock:
            self.db.execute("INSERT INTO runs VALUES(?,?,NULL)", (run, created))
            self.put(run, "run", "run", created=created, **data)

    def put(self, run: str, kind: str, id: str, **data) -> dict:
        """Create or change one item. Pages that are open get it at once."""
        with self.changed:
            old = self._one("SELECT data FROM items WHERE run=? AND kind=? AND id=?", run, kind, id)
            new = (json.loads(old[0]) if old else {}) | data
            self.seq += 1
            self.db.execute("INSERT OR REPLACE INTO items VALUES(?,?,?,?,?)",
                            (run, kind, id, self.seq, json.dumps(new, ensure_ascii=False)))
            self.changed.notify_all()
            return new | {"id": id}

    def add_source(self, run: str, id: str, **data) -> dict:
        with self.lock:
            known = self.item(run, "source", id)
            if known:
                return known
            n = self._one("SELECT COUNT(*) FROM items WHERE run=? AND kind='source'", run)[0] + 1
            return self.put(run, "source", id, n=n, **data)

    def item(self, run: str, kind: str, id: str) -> dict | None:
        row = self._one("SELECT data FROM items WHERE run=? AND kind=? AND id=?", run, kind, id)
        return json.loads(row[0]) | {"id": id} if row else None

    def items(self, run: str, kind: str) -> list[dict]:
        rows = self._all("SELECT id, data FROM items WHERE run=? AND kind=?", run, kind)
        return [json.loads(d) | {"id": i} for i, d in rows]

    def since(self, run: str, seq: int) -> list[dict]:
        rows = self._all("SELECT kind, id, seq, data FROM items WHERE run=? AND seq>? ORDER BY seq", run, seq)
        return [{"kind": k, "id": i, "seq": s, "data": json.loads(d)} for k, i, s, d in rows]

    def wait(self, run: str, seq: int, timeout: float) -> list[dict]:
        with self.changed:
            return self.changed.wait_for(lambda: self.since(run, seq), timeout)

    def runs(self) -> list[dict]:
        rows = self._all("SELECT r.id, i.data FROM runs r JOIN items i ON i.run=r.id AND i.kind='run' "
                         "WHERE r.deleted IS NULL ORDER BY r.created DESC")
        return [json.loads(d) | {"id": i} for i, d in rows]

    def exists(self, run: str) -> bool:
        return bool(self._one("SELECT 1 FROM runs WHERE id=? AND deleted IS NULL", run))

    def delete_run(self, run: str, undo: bool = False):
        with self.lock:
            self.db.execute("UPDATE runs SET deleted=? WHERE id=?", (None if undo else time.time(), run))

    def empty_bin(self, older_than: float = 0):
        """Really remove deleted runs, and the pages that no other run or shelf needs."""
        with self.lock:
            self.db.execute("BEGIN")
            try:
                gone = [r for r, in self._all("SELECT id FROM runs WHERE deleted < ?", time.time() - older_than)]
                for r in gone:
                    for table, col in (("items", "run"), ("steps", "run"), ("runs", "id")):
                        self.db.execute(f"DELETE FROM {table} WHERE {col}=?", (r,))
                if gone:
                    self._drop_unused_pages()
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            if gone:
                self.db.execute("VACUUM")
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def _drop_unused_pages(self):
        self.db.execute("DELETE FROM pages WHERE shelf=0 AND id NOT IN (SELECT id FROM items WHERE kind='source')")
        self.db.execute("DELETE FROM passages WHERE page NOT IN (SELECT id FROM pages)")
        self.db.execute("DELETE FROM addresses WHERE page NOT IN (SELECT id FROM pages)")

    # finished steps
    def done(self, run: str, key: str):
        row = self._one("SELECT data FROM steps WHERE run=? AND key=?", run, key)
        return json.loads(row[0]) if row else None

    def finish(self, run: str, key: str, data):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO steps VALUES(?,?,?)", (run, key, json.dumps(data, ensure_ascii=False)))

    # saved pages
    def page_id(self, key: str) -> str | None:
        row = self._one("SELECT page FROM addresses WHERE key=?", key)
        return row[0] if row else None

    def save_page(self, id: str, keys: list[str], url: str, site: str, page: Page, origin: str, shelf: bool = False):
        with self.lock:
            self.db.execute("BEGIN")
            try:
                if not self._one("SELECT 1 FROM pages WHERE id=?", id):
                    self.db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                    (id, url, site, page.title or url, page.published, page.text,
                                     int(page.hidden_orders), time.time(), origin, int(shelf), int(page.joke)))
                    self.db.executemany("INSERT INTO passages VALUES(?,?,?,?)",
                                        [(t, id, a, b) for a, b, t in passages(page.text)])
                elif shelf:
                    self.db.execute("UPDATE pages SET shelf=1 WHERE id=?", (id,))
                self.db.executemany("INSERT OR REPLACE INTO addresses VALUES(?,?)", [(k, id) for k in keys])
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def page(self, id: str) -> dict | None:
        row = self._one("SELECT id, url, site, title, published, text, hidden_orders, saved, origin, joke FROM pages WHERE id=?", id)
        return dict(zip(("id", "url", "site", "title", "published", "text", "hidden_orders", "saved", "origin", "joke"), row)) if row else None

    def seen_again(self, id: str):
        """The page was asked again and still says the same."""
        self.db.execute("UPDATE pages SET saved=? WHERE id=?", (time.time(), id))

    def shelf(self) -> list[dict]:
        rows = self._all("SELECT id, title, url, LENGTH(text) FROM pages WHERE shelf=1 ORDER BY saved")
        return [{"id": i, "title": t, "name": u, "size": n} for i, t, u, n in rows]

    def unshelf(self, id: str, undo: bool = False):
        """The file leaves the shelf. Reports that used it keep their copy."""
        with self.lock:
            self.db.execute("UPDATE pages SET shelf=? WHERE id=?", (int(undo), id))

    def find(self, text: str, pages: list[str], limit: int) -> list[tuple[str, int, int]]:
        """Best passages for some words, as (page, first line, last line)."""
        terms = list(dict.fromkeys(w for w in re.findall(r"\w+", text.lower()) if len(w) > 2))[:40]
        if not terms or not pages:
            return []
        query = " OR ".join(f'"{t}"' for t in terms)
        return self._all(f"SELECT page, first, last FROM passages WHERE passages MATCH ? AND page IN "
                         f"({','.join('?' * len(pages))}) ORDER BY rank LIMIT ?", query, *pages, limit)
