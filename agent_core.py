"""Core coding agent: structured planning, execution, traceback parsing, and verification."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent_context import ConversationMemory, ProjectContext
from agent_index import ProjectIndex
from agent_providers import ProviderManager
from agent_tools import CommandResult, SafeToolbox


@dataclass
class PlanStep:
    description: str
    action: str  # write_file | edit_files | run_tests | run_command
    params: Dict[str, Any] = field(default_factory=dict)
    risky: bool = False
    status: str = "pending"  # pending | done | failed | skipped


@dataclass
class ExecutionPlan:
    task: str
    steps: List[PlanStep] = field(default_factory=list)


def parse_traceback_locations(traceback_text: str) -> List[Tuple[str, int]]:
    """Extract (file_path, line_number) pairs from Python tracebacks."""
    pattern = re.compile(r'File "([^"]+)", line (\d+)')
    return [(m.group(1), int(m.group(2))) for m in pattern.finditer(traceback_text)]


class CodingAgent:
    """Plans and executes multi-step coding tasks using SafeToolbox and ProviderManager."""

    def __init__(
        self,
        root_dir: str,
        provider_manager: ProviderManager,
        toolbox: Optional[SafeToolbox] = None,
        approval_cb: Optional[Callable[[str], bool]] = None,
    ):
        self.root_dir = root_dir
        self.providers = provider_manager
        self.toolbox = toolbox or SafeToolbox(root_dir, approval_cb=approval_cb)
        self.context = ProjectContext(root_dir)
        self.index = ProjectIndex(root_dir)
        self.memory = ConversationMemory()
        self.approval_cb = approval_cb

    def plan_task(self, task: str) -> ExecutionPlan:
        """Ask the provider for a JSON execution plan, or fallback to a single-step plan."""
        prompt = (
            "Return ONLY a JSON object with key 'steps', where each step has "
            "'description', 'action' (write_file|edit_files|run_tests|run_command), "
            "'params' (dict), and optional 'risky' (bool).\n"
            f"Task: {task}"
        )
        self.memory.add("user", prompt)
        raw = self.providers.chat(self.memory.messages)
        self.memory.add("assistant", raw)
        steps: List[PlanStep] = []
        try:
            start = raw.find("{")
            end = raw.rfind("}")
            payload = json.loads(raw[start : end + 1]) if start != -1 and end != -1 else {}
            for item in payload.get("steps", []):
                steps.append(
                    PlanStep(
                        description=item.get("description", "Step"),
                        action=item.get("action", "run_tests"),
                        params=item.get("params", {}),
                        risky=bool(item.get("risky", False)),
                    )
                )
        except Exception:
            pass
        return ExecutionPlan(task=task, steps=steps)

    def execute_step(self, step: PlanStep) -> Dict[str, Any]:
        if step.risky and self.approval_cb and not self.approval_cb(f"Approve risky step: {step.description}?"):
            step.status = "skipped"
            return {"status": "skipped", "reason": "User declined risky step"}

        if step.action == "write_file":
            path = step.params["path"]
            content = step.params["content"]
            cid = self.toolbox.checkpoints.create_checkpoint([path], label="step_write")
            rel = self.toolbox.write_file(path, content)
            step.status = "done"
            return {"status": "done", "checkpoint": cid, "written": [rel]}

        if step.action == "edit_files":
            edits = step.params["edits"]
            cid, written = self.toolbox.multi_file_edit(edits)
            step.status = "done"
            return {"status": "done", "checkpoint": cid, "written": written}

        if step.action == "run_tests":
            res: CommandResult = self.toolbox.run_tests(
                target=step.params.get("target"),
                runner=step.params.get("runner", "auto"),
            )
            step.status = "done" if res.returncode == 0 else "failed"
            return {
                "status": step.status,
                "returncode": res.returncode,
                "stdout": res.stdout,
                "stderr": res.stderr,
                "command": res.command,
                "cwd": res.cwd,
            }

        if step.action == "run_command":
            res = self.toolbox.run_command(step.params["command"])
            step.status = "done" if res.returncode == 0 else "failed"
            return {
                "status": step.status,
                "returncode": res.returncode,
                "stdout": res.stdout,
                "stderr": res.stderr,
                "command": res.command,
                "cwd": res.cwd,
            }

        step.status = "failed"
        return {"status": "failed", "reason": f"Unknown action: {step.action}"}
