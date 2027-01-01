"""SQLite-backed persistent memory store with project isolation and secret redaction."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from dataclasses import dataclass
from typing import List, Optional

from agent_index import redact_secrets

VALID_CATEGORIES = ("working", "episodic", "semantic", "procedural", "project")


@dataclass
class MemoryRecord:
    id: int
    project_id: str
    category: str
    content: str
    verified: bool
    usefulness: float
    created_at: float


class MemoryStore:
    """Persistent SQLite store separated by project_id."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.realpath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    verified INTEGER NOT NULL DEFAULT 0,
                    usefulness REAL NOT NULL DEFAULT 1.0,
                    created_at REAL NOT NULL,
                    UNIQUE(project_id, category, content_hash)
                )
                """
            )

    def add(
        self,
        project_id: str,
        category: str,
        content: str,
        verified: bool = False,
        usefulness: float = 1.0,
    ) -> bool:
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid memory category: {category}")
        clean = redact_secrets(content.strip())
        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO memories
                (project_id, category, content, content_hash, verified, usefulness, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (project_id, category, clean, digest, int(verified), usefulness, now),
            )
            return cur.rowcount > 0

    def list_by_project(self, project_id: str, category: Optional[str] = None) -> List[MemoryRecord]:
        with self._connect() as conn:
            if category:
                rows = conn.execute(
                    "SELECT id, project_id, category, content, verified, usefulness, created_at "
                    "FROM memories WHERE project_id = ? AND category = ? ORDER BY created_at DESC",
                    (project_id, category),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, project_id, category, content, verified, usefulness, created_at "
                    "FROM memories WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
        return [
            MemoryRecord(r[0], r[1], r[2], r[3], bool(r[4]), r[5], r[6])
            for r in rows
        ]

    def delete_project_memories(self, project_id: str, category: Optional[str] = None) -> int:
        with self._connect() as conn:
            if category:
                cur = conn.execute("DELETE FROM memories WHERE project_id = ? AND category = ?", (project_id, category))
            else:
                cur = conn.execute("DELETE FROM memories WHERE project_id = ?", (project_id,))
            return cur.rowcount
