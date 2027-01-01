"""High-level memory manager with keyword retrieval and ranking."""

from __future__ import annotations

import difflib
import os
import re
import shutil
import time
from typing import List, Optional, Tuple

from agent_memory.core.memory_store import MemoryRecord, MemoryStore


class MemoryManager:
    """Manages selective, project-aware memory retrieval and persistence."""

    def __init__(self, root_dir: str, db_path: Optional[str] = None):
        self.root_dir = os.path.realpath(root_dir)
        self.project_id = self.root_dir
        self.db_path = db_path or os.path.join(self.root_dir, ".code_ai_memory.db")
        self.store = MemoryStore(self.db_path)

    def remember(
        self,
        category: str,
        content: str,
        verified: bool = False,
        usefulness: float = 1.0,
    ) -> bool:
        return self.store.add(self.project_id, category, content, verified=verified, usefulness=usefulness)

    def retrieve(self, query: str, category: Optional[str] = None, limit: int = 5) -> List[MemoryRecord]:
        tokens = [t for t in re.split(r"[^a-zA-Z0-9_]+", query.lower()) if t]
        records = self.store.list_by_project(self.project_id, category=category)
        if not tokens:
            return records[:limit]
        now = time.time()
        scored = []
        for rec in records:
            low = rec.content.lower()
            overlap = sum(low.count(tok) for tok in tokens)
            if overlap == 0:
                continue
            recency_bonus = 1.0 / (1.0 + max(0.0, now - rec.created_at) / 86400.0)
            score = overlap * rec.usefulness + recency_bonus + (0.5 if rec.verified else 0.0)
            scored.append((score, rec))
        scored.sort(key=lambda x: -x[0])
        return [r for _, r in scored[:limit]]

    def clear(self, category: Optional[str] = None) -> int:
        return self.store.delete_project_memories(self.project_id, category=category)

    def export_json(self) -> List[dict]:
        """Export all memories for this project as JSON-serializable dicts."""
        return [
            {
                "id": r.id,
                "category": r.category,
                "content": r.content,
                "verified": r.verified,
                "usefulness": r.usefulness,
                "created_at": r.created_at,
            }
            for r in self.store.list_by_project(self.project_id)
        ]

    def prune_older_than(self, max_age_seconds: float) -> int:
        """Delete unverified memories older than max_age_seconds."""
        cutoff = time.time() - max_age_seconds
        with self.store._connect() as conn:
            cur = conn.execute(
                "DELETE FROM memories WHERE project_id = ? AND verified = 0 AND created_at < ?",
                (self.project_id, cutoff),
            )
            return cur.rowcount

    def edit_record(self, record_id: int, new_content: str, verified: Optional[bool] = None) -> str:
        """Edit a memory record and return unified diff; preserves previous version in memory_versions."""
        from agent_index import redact_secrets
        clean_new = redact_secrets(new_content.strip())
        with self.store._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS memory_versions (id INTEGER PRIMARY KEY AUTOINCREMENT, record_id INTEGER, old_content TEXT, saved_at REAL)"
            )
            row = conn.execute(
                "SELECT content FROM memories WHERE id = ? AND project_id = ?",
                (record_id, self.project_id),
            ).fetchone()
            if not row:
                raise KeyError(f"Memory record {record_id} not found")
            old_content = row[0]
            conn.execute(
                "INSERT INTO memory_versions (record_id, old_content, saved_at) VALUES (?, ?, ?)",
                (record_id, old_content, time.time()),
            )
            if verified is None:
                conn.execute("UPDATE memories SET content = ? WHERE id = ?", (clean_new, record_id))
            else:
                conn.execute("UPDATE memories SET content = ?, verified = ? WHERE id = ?", (clean_new, int(verified), record_id))
        return "".join(difflib.unified_diff(old_content.splitlines(True), clean_new.splitlines(True), fromfile="before", tofile="after"))

    def preview_rewrite(self, record_id: int, rewritten_content: str) -> str:
        """Return diff preview without modifying the stored record."""
        from agent_index import redact_secrets
        clean_new = redact_secrets(rewritten_content.strip())
        with self.store._connect() as conn:
            row = conn.execute(
                "SELECT content FROM memories WHERE id = ? AND project_id = ?",
                (record_id, self.project_id),
            ).fetchone()
            if not row:
                raise KeyError(f"Memory record {record_id} not found")
            return "".join(difflib.unified_diff(row[0].splitlines(True), clean_new.splitlines(True), fromfile="original", tofile="rewritten"))

    def backup_sqlite(self, backup_path: str) -> str:
        os.makedirs(os.path.dirname(os.path.realpath(backup_path)), exist_ok=True)
        shutil.copy2(self.db_path, backup_path)
        return backup_path

    def restore_sqlite(self, backup_path: str) -> None:
        if not os.path.exists(backup_path):
            raise FileNotFoundError(f"Backup not found: {backup_path}")
        shutil.copy2(backup_path, self.db_path)
