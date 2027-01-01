"""Task state and bounded execution limits."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class TaskLimits:
    max_iterations: int = 12
    max_retries: int = 2
    max_tool_calls: int = 20
    max_context_chars: int = 12000
    max_output_chars: int = 16000


@dataclass
class ManagedTask:
    task_id: str
    description: str
    status: str = "pending"  # pending | running | completed | failed | cancelled
    completed_steps: List[int] = field(default_factory=list)
    tool_calls: int = 0
    retries: int = 0


class TaskManager:
    """Persists and tracks task lifecycle."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.state_file = os.path.join(self.root_dir, ".code_ai_task_state.json")

    def save(self, task: ManagedTask) -> None:
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(asdict(task), f, indent=2)

    def load(self) -> Optional[ManagedTask]:
        if not os.path.exists(self.state_file):
            return None
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                return ManagedTask(**json.load(f))
        except Exception:
            return None
