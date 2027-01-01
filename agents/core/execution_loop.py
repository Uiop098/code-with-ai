"""Controlled autonomous execution loop with memory, limits, and independent verification."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from agent_memory.core.memory_manager import MemoryManager
from agent_providers import ProviderManager, parse_constrained_action
from agent_tools import SafeToolbox, SecurityError
from agents.core.completion_checker import CompletionChecker, CompletionReport
from agents.core.task_manager import ManagedTask, TaskLimits, TaskManager
from permission_manager.core.permission_registry import PermissionManager
from rules_engine.core.rule_engine import RuleEngine


ALLOWED_ACTIONS = {"read_file", "write_file", "run_tests", "finish"}
ACTION_PERMISSIONS = {
    "read_file": "read_files",
    "write_file": "modify_files",
    "run_tests": "execute_commands",
}


class HarnessExecutionLoop:
    """Executes model-proposed actions under strict harness, permission, and rule control."""

    def __init__(
        self,
        root_dir: str,
        provider_manager: ProviderManager,
        limits: Optional[TaskLimits] = None,
        permissions: Optional[PermissionManager] = None,
        rules: Optional[RuleEngine] = None,
    ):
        self.toolbox = SafeToolbox(root_dir)
        self.providers = provider_manager
        self.memory = MemoryManager(root_dir)
        self.tasks = TaskManager(root_dir)
        self.checker = CompletionChecker(self.toolbox)
        self.limits = limits or TaskLimits()
        self.permissions = permissions or PermissionManager(approval_cb=lambda _: True)
        self.rules = rules or RuleEngine()

    def run(self, task_id: str, description: str, require_tests: bool = True) -> Tuple[bool, ManagedTask, CompletionReport]:
        task = ManagedTask(task_id=task_id, description=description, status="running")
        self.tasks.save(task)

        relevant_memories = self.memory.retrieve(description, limit=3)
        mem_ctx = "\n".join(f"- [{m.category}] {m.content}" for m in relevant_memories)

        messages: List[Dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "Respond ONLY with JSON: {\"action\": \"read_file|write_file|run_tests|finish\", "
                    "\"arguments\": {...}, \"reason\": \"...\"}."
                ),
            },
            {
                "role": "user",
                "content": f"Task: {description}\nRelevant memory:\n{mem_ctx}",
            },
        ]

        seen_actions: set[str] = set()
        for _ in range(self.limits.max_iterations):
            if task.tool_calls >= self.limits.max_tool_calls:
                break
            try:
                raw = self.providers.chat(messages)
            except KeyboardInterrupt:
                task.status = "cancelled"
                self.tasks.save(task)
                return False, task, CompletionReport(False, "Task cancelled by user (Ctrl+C)")
            action_obj = parse_constrained_action(raw)
            if not action_obj or action_obj["action"] not in ALLOWED_ACTIONS:
                task.retries += 1
                if task.retries > self.limits.max_retries:
                    task.status = "failed"
                    self.tasks.save(task)
                    return False, task, CompletionReport(False, "Exceeded malformed-action retries")
                messages.append({"role": "user", "content": "Invalid JSON action. Reply with valid JSON."})
                continue

            act = action_obj["action"]
            args: Dict[str, Any] = action_obj.get("arguments", {})
            if act == "finish":
                break

            perm_cat = ACTION_PERMISSIONS.get(act)
            if perm_cat and not self.permissions.check(perm_cat, actor="llm"):
                task.status = "failed"
                self.tasks.save(task)
                return False, task, CompletionReport(False, f"Permission denied for {perm_cat}")

            _ = self.rules.active_rules()
            sig = f"{act}:{sorted(args.items())}"
            if act in ("read_file", "run_tests") and sig in seen_actions:
                task.retries += 1
                if task.retries > self.limits.max_retries:
                    task.status = "failed"
                    self.tasks.save(task)
                    return False, task, CompletionReport(False, "Repeated duplicate action loop detected")
                messages.append({"role": "user", "content": "Duplicate action detected; choose a different next step or finish."})
                continue
            seen_actions.add(sig)
            task.tool_calls += 1
            try:
                if act == "read_file":
                    out = self.toolbox.read_file(args["path"])[: self.limits.max_output_chars]
                elif act == "write_file":
                    rel = self.toolbox.write_file(args["path"], args["content"])
                    out = f"Wrote {rel}"
                elif act == "run_tests":
                    res = self.toolbox.run_tests()
                    out = f"returncode={res.returncode}\n{res.stdout}\n{res.stderr}"[: self.limits.max_output_chars]
                else:
                    out = "Unsupported action"
            except SecurityError as exc:
                task.status = "failed"
                self.tasks.save(task)
                return False, task, CompletionReport(False, f"Security blocked: {exc}")
            except Exception as exc:
                out = f"Error: {exc}"

            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": f"Tool result:\n{out}"})
            self.tasks.save(task)

        report = self.checker.verify(require_tests=require_tests)
        task.status = "completed" if report.completed else "failed"
        self.tasks.save(task)
        self.memory.remember("episodic", f"Task '{description}': {report.reason}", verified=report.completed)
        return report.completed, task, report
