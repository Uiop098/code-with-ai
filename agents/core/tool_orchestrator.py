"""Dynamic tool discovery, argument validation, permission enforcement, and history."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from permission_manager.core.permission_registry import PermissionManager


@dataclass
class ToolSpec:
    name: str
    description: str
    required_args: List[str]
    permission: str
    handler: Callable[[Dict[str, Any]], Any]


@dataclass
class ToolCallRecord:
    tool: str
    args: Dict[str, Any]
    success: bool
    output: Any = None
    error: str = ""


class ToolOrchestrator:
    """Discovers, validates, authorizes, and executes tools."""

    def __init__(self, permissions: Optional[PermissionManager] = None):
        self.permissions = permissions or PermissionManager(approval_cb=lambda _: True)
        self.tools: Dict[str, ToolSpec] = {}
        self.history: List[ToolCallRecord] = []

    def register(self, spec: ToolSpec) -> None:
        self.tools[spec.name] = spec

    def list_tools(self) -> List[str]:
        return sorted(self.tools.keys())

    def select_for_task(self, query: str) -> List[str]:
        q = query.lower()
        return [
            name for name, spec in sorted(self.tools.items())
            if any(tok in spec.description.lower() or tok in name.lower() for tok in q.split())
        ]

    def execute(self, name: str, args: Dict[str, Any], actor: str = "agent") -> ToolCallRecord:
        spec = self.tools.get(name)
        if not spec:
            rec = ToolCallRecord(tool=name, args=args, success=False, error=f"Unknown tool: {name}")
            self.history.append(rec)
            return rec

        missing = [k for k in spec.required_args if k not in args]
        if missing:
            rec = ToolCallRecord(tool=name, args=args, success=False, error=f"Missing required args: {missing}")
            self.history.append(rec)
            return rec

        if not self.permissions.check(spec.permission, actor=actor):
            rec = ToolCallRecord(tool=name, args=args, success=False, error=f"Permission denied: {spec.permission}")
            self.history.append(rec)
            return rec

        try:
            out = spec.handler(args)
            rec = ToolCallRecord(tool=name, args=args, success=True, output=out)
        except Exception as exc:
            rec = ToolCallRecord(tool=name, args=args, success=False, error=str(exc))
        self.history.append(rec)
        return rec
