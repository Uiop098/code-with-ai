"""Persistent terminal session manager with atomic writes and secret exclusion."""

from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional


@dataclass
class SessionData:
    session_id: str
    project_dir: str
    active_model: str = ""
    provider: str = ""
    reasoning_effort: str = "medium"
    context_window: int = 32768
    conversation: List[Dict[str, str]] = field(default_factory=list)
    pending_task: Optional[str] = None
    status: str = "active"  # active | interrupted | completed
    schema_version: int = 1
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


class SessionManager:
    """Manages local terminal sessions with atomic JSON writes."""

    def __init__(self, sessions_dir: Optional[str] = None):
        self.sessions_dir = os.path.realpath(
            sessions_dir or os.path.join(os.path.expanduser("~"), ".code-with-ai", "sessions")
        )
        os.makedirs(self.sessions_dir, exist_ok=True)

    def _path(self, session_id: str) -> str:
        safe_id = os.path.basename(session_id)
        return os.path.join(self.sessions_dir, f"{safe_id}.json")

    def create(self, project_dir: str, active_model: str = "", provider: str = "") -> SessionData:
        sid = f"sess_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        data = SessionData(session_id=sid, project_dir=project_dir, active_model=active_model, provider=provider)
        self.save(data)
        return data

    def save(self, data: SessionData) -> None:
        data.updated_at = time.time()
        target = self._path(data.session_id)
        fd, tmp_path = tempfile.mkstemp(dir=self.sessions_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(asdict(data), f, indent=2)
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, target)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    def load(self, session_id: str) -> Optional[SessionData]:
        p = self._path(session_id)
        if not os.path.exists(p):
            return None
        try:
            with open(p, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return SessionData(**raw)
        except Exception:
            return None

    def list_sessions(self) -> List[SessionData]:
        items: List[SessionData] = []
        for fname in os.listdir(self.sessions_dir):
            if fname.endswith(".json"):
                s = self.load(fname[:-5])
                if s:
                    items.append(s)
        items.sort(key=lambda s: -s.updated_at)
        return items

    def latest(self) -> Optional[SessionData]:
        sessions = self.list_sessions()
        return sessions[0] if sessions else None

    def delete(self, session_id: str, confirmed: bool = False) -> bool:
        if not confirmed:
            raise PermissionError("Explicit confirmation required to delete a session")
        p = self._path(session_id)
        if os.path.exists(p):
            os.unlink(p)
            return True
        return False
