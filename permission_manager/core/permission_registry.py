"""Centralized least-privilege permission manager with audit logging."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional


PERMISSION_LEVELS = ("denied", "ask", "task", "project", "always")

DEFAULT_PERMISSIONS: Dict[str, str] = {
    "read_files": "project",
    "create_files": "ask",
    "modify_files": "ask",
    "delete_files": "ask",
    "execute_commands": "ask",
    "install_packages": "ask",
    "access_network": "ask",
    "access_git": "project",
    "commit_changes": "ask",
    "push_changes": "ask",
    "read_memory": "project",
    "modify_memory": "ask",
    "apply_updates": "ask",
    "restore_backups": "ask",
}


@dataclass
class AuditEntry:
    timestamp: float
    action: str
    decision: str
    actor: str
    reason: str


class PermissionManager:
    """Enforces least-privilege permissions; LLM cannot grant itself permissions."""

    def __init__(self, approval_cb: Optional[Callable[[str], bool]] = None):
        self.permissions: Dict[str, str] = dict(DEFAULT_PERMISSIONS)
        self.approval_cb = approval_cb
        self.audit_log: List[AuditEntry] = []

    def get_level(self, category: str) -> str:
        return self.permissions.get(category, "denied")

    def grant(self, category: str, level: str, actor: str = "user") -> None:
        if actor == "llm":
            raise PermissionError("LLM cannot grant itself permissions")
        if level not in PERMISSION_LEVELS:
            raise ValueError(f"Invalid permission level: {level}")
        self.permissions[category] = level
        self.audit_log.append(AuditEntry(time.time(), f"grant:{category}", level, actor, "User granted"))

    def revoke(self, category: str, actor: str = "user") -> None:
        self.permissions[category] = "denied"
        self.audit_log.append(AuditEntry(time.time(), f"revoke:{category}", "denied", actor, "Revoked immediately"))

    def check(self, category: str, actor: str = "harness") -> bool:
        level = self.get_level(category)
        if level == "denied":
            self.audit_log.append(AuditEntry(time.time(), category, "denied", actor, "Policy denied"))
            return False
        if level in ("task", "project", "always"):
            self.audit_log.append(AuditEntry(time.time(), category, "allowed", actor, f"Level={level}"))
            return True
        # level == "ask"
        approved = bool(self.approval_cb and self.approval_cb(f"Approve {category}?"))
        self.audit_log.append(AuditEntry(time.time(), category, "allowed" if approved else "denied", actor, "Prompted"))
        return approved
