"""Une ligne par proposition. L'original reste intact après une correction."""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .models import Draft


def connect():
    path = os.getenv("DB_PATH") or Path(__file__).parents[1] / "offers.sqlite3"
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def init():
    with closing(connect()) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS offers (
                id TEXT PRIMARY KEY,
                original TEXT NOT NULL,
                current_draft TEXT NOT NULL,
                revision INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                approved_at TEXT
            )
        """)


def now():
    return datetime.now(timezone.utc).isoformat()


def create(proposal: dict):
    key = uuid4().hex
    timestamp = now()
    with closing(connect()) as conn, conn:
        conn.execute("INSERT INTO offers VALUES (?, ?, ?, 1, ?, ?, NULL)",
                     (key, json.dumps(proposal, ensure_ascii=False),
                      json.dumps(proposal["draft"], ensure_ascii=False), timestamp, timestamp))
    return get(key)


def decode(row):
    original = json.loads(row["original"])
    return {**original, "id": row["id"], "revision": row["revision"],
            "generated": original["draft"], "draft": json.loads(row["current_draft"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "approved_at": row["approved_at"]}


def get(key: str):
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM offers WHERE id = ?", (key,)).fetchone()
    return decode(row) if row else None


def history():
    with closing(connect()) as conn:
        return [decode(r) for r in conn.execute("SELECT * FROM offers ORDER BY updated_at DESC")]


def save(key: str, revision: int, draft: Draft, approve: bool):
    # La même version ne peut être approuvée deux fois, même depuis deux onglets.
    stamp = now()
    with closing(connect()) as conn, conn:
        changed = conn.execute("""
            UPDATE offers SET current_draft = ?, updated_at = ?, approved_at = ?,
                revision = revision + 1
            WHERE id = ? AND revision = ? AND approved_at IS NULL
        """, (draft.model_dump_json(), stamp, stamp if approve else None, key, revision))
        if not changed.rowcount:
            return None
    return get(key)
