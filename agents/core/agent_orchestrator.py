"""Dependency-aware task planning, phase tracking, and recovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agents.core.tool_orchestrator import ToolOrchestrator


@dataclass
class TaskNode:
    id: str
    tool: str
    args: Dict[str, Any] = field(default_factory=dict)
    depends_on: List[str] = field(default_factory=list)
    status: str = "pending"  # pending | done | failed


class AgentOrchestrator:
    """Executes dependency-ordered TaskNodes with phase tracking and bounded retries."""

    def __init__(self, orchestrator: ToolOrchestrator, max_retries: int = 1):
        self.orchestrator = orchestrator
        self.max_retries = max_retries
        self.phase: str = "planning"  # planning | executing | verifying | recovering | completed | failed

    def run_plan(self, nodes: List[TaskNode], completed_ids: Optional[set[str]] = None) -> Dict[str, Any]:
        done = set(completed_ids or set())
        self.phase = "executing"
        pending = [n for n in nodes if n.id not in done]

        while pending:
            progressed = False
            for node in list(pending):
                if not all(dep in done for dep in node.depends_on):
                    continue
                retries = 0
                while True:
                    rec = self.orchestrator.execute(node.tool, node.args)
                    if rec.success:
                        node.status = "done"
                        done.add(node.id)
                        pending.remove(node)
                        progressed = True
                        break
                    retries += 1
                    self.phase = "recovering"
                    if retries > self.max_retries:
                        node.status = "failed"
                        self.phase = "failed"
                        return {"status": "failed", "failed_node": node.id, "error": rec.error, "completed": sorted(done)}
            if not progressed:
                self.phase = "failed"
                return {"status": "failed", "error": "Unresolvable dependency cycle", "completed": sorted(done)}

        self.phase = "completed"
        return {"status": "completed", "completed": sorted(done)}
