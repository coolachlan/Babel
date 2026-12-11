"""SQLite storage. One file, no server. Vectors are stored as float32 blobs."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS items (
    id              TEXT PRIMARY KEY,
    kind            TEXT NOT NULL,              -- image | link | text
    title           TEXT NOT NULL DEFAULT '',
    description     TEXT NOT NULL DEFAULT '',   -- auto-generated, user-editable
    description_edited INTEGER NOT NULL DEFAULT 0,
    body_text       TEXT NOT NULL DEFAULT '',   -- note text / page text / extracted text
    url             TEXT,
    canonical_url   TEXT,
    source          TEXT NOT NULL DEFAULT 'upload', -- instagram | youtube | web | upload | note ...
    site_name       TEXT,
    author          TEXT,
    image_path      TEXT,                       -- reading copy (resized, not the original)
    thumb_path      TEXT,
    width           INTEGER,
    height          INTEGER,
    sha256          TEXT,
    dhash           TEXT,                       -- perceptual hash, hex, for near-duplicates
    tags            TEXT NOT NULL DEFAULT '[]', -- JSON list of {"tag","by"} ; doubles as alt text
    status          TEXT NOT NULL DEFAULT 'cart', -- cart (Returns Cart) | shelved
    source_date     REAL,                       -- when it was taken/published, if known
    created_at      REAL NOT NULL,              -- when it was saved to Babel
    updated_at      REAL NOT NULL,
    last_opened_at  REAL,
    open_count      INTEGER NOT NULL DEFAULT 0,
    deleted_at      REAL                        -- soft delete (undo-able)
);
CREATE INDEX IF NOT EXISTS idx_items_canonical ON items(canonical_url);
CREATE INDEX IF NOT EXISTS idx_items_sha ON items(sha256);
CREATE INDEX IF NOT EXISTS idx_items_created ON items(created_at);

CREATE TABLE IF NOT EXISTS annotations (
    id          TEXT PRIMARY KEY,
    item_id     TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    body        TEXT NOT NULL,
    created_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS shelves (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    color       TEXT NOT NULL DEFAULT 'green',
    icon        TEXT NOT NULL DEFAULT 'book',
    auto_sort   INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS item_shelves (
    item_id     TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    shelf_id    TEXT NOT NULL REFERENCES shelves(id) ON DELETE CASCADE,
    added_by    TEXT NOT NULL DEFAULT 'user',   -- user | suggestion | auto
    added_at    REAL NOT NULL,
    PRIMARY KEY (item_id, shelf_id)
);

CREATE TABLE IF NOT EXISTS reading_rooms (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    brief       TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS reading_room_items (
    room_id     TEXT NOT NULL REFERENCES reading_rooms(id) ON DELETE CASCADE,
    item_id     TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    feedback    INTEGER NOT NULL DEFAULT 1,     -- 1 = keep/more like this, -1 = less like this
    added_at    REAL NOT NULL,
    PRIMARY KEY (room_id, item_id)
);

CREATE TABLE IF NOT EXISTS embeddings (
    item_id     TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    modality    TEXT NOT NULL,                  -- text | image
    model       TEXT NOT NULL,
    vector      BLOB NOT NULL,
    PRIMARY KEY (item_id, modality, model)
);

CREATE TABLE IF NOT EXISTS cache (
    key         TEXT PRIMARY KEY,
    value       BLOB NOT NULL
);
"""


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def now() -> float:
    return time.time()


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._local = threading.local()
        self._write_lock = threading.Lock()
        with self.connect() as c:
            c.executescript(SCHEMA)
            self._migrate(c)

    # Columns added after the first release: (table, column, definition). Applied once, in order.
    MIGRATIONS = [
        ("items", "image_text", "TEXT"),  # JSON from ocr.ImageText; NULL = not read yet
        # Dusty Shelf (see dusty.py)
        ("items", "dusted_at", "REAL"),          # on the Dusty Shelf since; NULL = in the library
        ("items", "dust", "TEXT"),               # JSON: what was packed away, where, how big
        ("items", "dust_snooze_until", "REAL"),  # "keep it": don't suggest it again before this
    ]

    def _migrate(self, c: sqlite3.Connection) -> None:
        for table, column, definition in self.MIGRATIONS:
            have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
            if column not in have:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def connect(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            self._local.conn = conn
        return conn

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        with self._write_lock:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        r = self.connect().execute(sql, args).fetchone()
        return dict(r) if r else None

    def all(self, sql: str, args: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.connect().execute(sql, args).fetchall()]

    # -- small helpers --------------------------------------------------------
    def cache_get(self, key: str) -> bytes | None:
        r = self.one("SELECT value FROM cache WHERE key = ?", (key,))
        return r["value"] if r else None

    def cache_set(self, key: str, value: bytes) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO cache(key, value) VALUES (?, ?)", (key, value))


def item_row_to_dict(row: dict) -> dict[str, Any]:
    d = dict(row)
    d["tags"] = json.loads(d.get("tags") or "[]")
    d["description_edited"] = bool(d.get("description_edited"))
    raw = d.get("image_text")
    try:
        d["image_text"] = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        d["image_text"] = None
    try:
        d["dust"] = json.loads(d["dust"]) if d.get("dust") else None
    except (TypeError, ValueError):
        d["dust"] = None
    return d
