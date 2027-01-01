"""Multi-agent collaboration: messaging, shared context, bounded parallel execution, and independent review."""

from __future__ import annotations

import concurrent.futures
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

from agents.core.agent_registry import AgentRegistry
from permission_manager.core.permission_registry import PermissionManager


@dataclass
class AgentMessage:
    sender: str
    recipient: str
    task_id: str
    msg_type: str
    payload: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)


class MessageBus:
    """Validated, task-scoped agent-to-agent message bus."""

    def __init__(self):
        self.messages: List[AgentMessage] = []

    def send(self, msg: AgentMessage) -> None:
        if not msg.sender or not msg.recipient or not msg.task_id or not msg.msg_type:
            raise ValueError("Invalid AgentMessage: missing required fields")
        if not isinstance(msg.payload, dict):
            raise ValueError("Invalid AgentMessage: payload must be a dict")
        self.messages.append(msg)

    def for_task(self, task_id: str) -> List[AgentMessage]:
        return [m for m in self.messages if m.task_id == task_id]


@dataclass
class SharedTaskContext:
    task_id: str
    requirements: List[str] = field(default_factory=list)
    completed_subtasks: Set[str] = field(default_factory=set)
    modified_files: Set[str] = field(default_factory=set)
    findings: List[str] = field(default_factory=list)


@dataclass
class Subtask:
    id: str
    role: str
    target_files: List[str]
    handler: Callable[[SharedTaskContext], Any]
    depends_on: List[str] = field(default_factory=list)


class MultiAgentCoordinator:
    """Schedules independent subtasks in parallel (max 4 workers) with conflict detection."""

    def __init__(
        self,
        max_workers: int = 2,
        permissions: Optional[PermissionManager] = None,
    ):
        self.max_workers = min(max(1, max_workers), 4)
        self.registry = AgentRegistry()
        self.bus = MessageBus()
        self.permissions = permissions or PermissionManager(approval_cb=lambda _: True)
        self.contexts: Dict[str, SharedTaskContext] = {}
        self.role_models: Dict[str, str] = {}

    def assign_model_for_role(self, role: str, model_id: str) -> None:
        self.role_models[role] = model_id

    def get_model_for_role(self, role: str, default: Optional[str] = None) -> Optional[str]:
        return self.role_models.get(role, default)

    def consensus(self, proposals: Dict[str, str]) -> Dict[str, Any]:
        """Compare independent agent proposals and surface agreements/disagreements."""
        unique = sorted(set(proposals.values()))
        return {
            "agreed": len(unique) == 1 and len(proposals) > 0,
            "proposals": dict(proposals),
            "disagreements": [] if len(unique) <= 1 else unique,
        }

    def get_context(self, task_id: str) -> SharedTaskContext:
        if task_id not in self.contexts:
            self.contexts[task_id] = SharedTaskContext(task_id=task_id)
        return self.contexts[task_id]

    def detect_file_conflicts(self, batch: List[Subtask]) -> List[str]:
        seen: Dict[str, str] = {}
        conflicts: List[str] = []
        for st in batch:
            for f in st.target_files:
                if f in seen:
                    conflicts.append(f"{f} ({seen[f]} vs {st.id})")
                else:
                    seen[f] = st.id
        return conflicts

    def verify_independent_review(self, author_role: str, reviewer_role: str) -> bool:
        return author_role != reviewer_role

    def run_parallel(self, task_id: str, subtasks: List[Subtask], timeout: float = 30.0) -> Dict[str, Any]:
        ctx = self.get_context(task_id)
        pending = [s for s in subtasks if s.id not in ctx.completed_subtasks]
        results: Dict[str, Any] = {}

        while pending:
            ready = [s for s in pending if all(d in ctx.completed_subtasks for d in s.depends_on)]
            if not ready:
                return {"status": "failed", "error": "Dependency deadlock", "results": results}
            conflicts = self.detect_file_conflicts(ready)
            if conflicts:
                return {"status": "conflict", "conflicts": conflicts, "results": results}

            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                fut_map = {pool.submit(st.handler, ctx): st for st in ready}
                for fut in concurrent.futures.as_completed(fut_map, timeout=timeout):
                    st = fut_map[fut]
                    results[st.id] = fut.result()
                    ctx.completed_subtasks.add(st.id)
                    ctx.modified_files.update(st.target_files)
                    pending.remove(st)
                    self.bus.send(AgentMessage(sender=st.role, recipient="coordinator", task_id=task_id, msg_type="result", payload={"subtask": st.id}))

        return {"status": "completed", "completed": sorted(ctx.completed_subtasks), "results": results}
