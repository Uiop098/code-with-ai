"""Controlled autonomous execution loop with memory, limits, and independent verification."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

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
        event_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.toolbox = SafeToolbox(root_dir)
        self.providers = provider_manager
        self.memory = MemoryManager(root_dir)
        self.tasks = TaskManager(root_dir)
        self.checker = CompletionChecker(self.toolbox)
        self.limits = limits or TaskLimits()
        self.permissions = permissions or PermissionManager(approval_cb=lambda _: True)
        self.rules = rules or RuleEngine()
        self.event_cb = event_cb

    def _emit(self, event_type: str, **payload: Any) -> None:
        if self.event_cb is not None:
            try:
                self.event_cb({"type": event_type, **payload})
            except Exception:
                pass

    def run(self, task_id: str, description: str, require_tests: bool = True) -> Tuple[bool, ManagedTask, CompletionReport]:
        task = ManagedTask(task_id=task_id, description=description, status="running")
        self.tasks.save(task)
        self._emit("start", task_id=task_id, description=description)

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
        for step_idx in range(self.limits.max_iterations):
            if task.tool_calls >= self.limits.max_tool_calls:
                break
            self._emit("thinking", iteration=step_idx + 1, max_iterations=self.limits.max_iterations)
            try:
                raw = self.providers.chat(messages)
            except KeyboardInterrupt:
                task.status = "cancelled"
                self.tasks.save(task)
                report = CompletionReport(False, "Task cancelled by user (Ctrl+C)")
                self._emit("done", passed=False, status=task.status, reason=report.reason)
                return False, task, report
            action_obj = parse_constrained_action(raw)
            if not action_obj or action_obj["action"] not in ALLOWED_ACTIONS:
                task.retries += 1
                if task.retries > self.limits.max_retries:
                    task.status = "failed"
                    self.tasks.save(task)
                    report = CompletionReport(False, "Exceeded malformed-action retries")
                    self._emit("done", passed=False, status=task.status, reason=report.reason)
                    return False, task, report
                messages.append({"role": "user", "content": "Invalid JSON action. Reply with valid JSON."})
                continue

            act = action_obj["action"]
            args: Dict[str, Any] = action_obj.get("arguments", {})
            reason = action_obj.get("reason", "")
            if act == "finish":
                self._emit("tool_done", action="finish", arguments=args, reason=reason, ok=True, output=reason or "Completed")
                break

            perm_cat = ACTION_PERMISSIONS.get(act)
            if perm_cat and not self.permissions.check(perm_cat, actor="llm"):
                task.status = "failed"
                self.tasks.save(task)
                report = CompletionReport(False, f"Permission denied for {perm_cat}")
                self._emit("tool_done", action=act, arguments=args, reason=reason, ok=False, output=report.reason)
                self._emit("done", passed=False, status=task.status, reason=report.reason)
                return False, task, report

            _ = self.rules.active_rules()
            sig = f"{act}:{sorted(args.items())}"
            if act in ("read_file", "run_tests") and sig in seen_actions:
                task.retries += 1
                if task.retries > self.limits.max_retries:
                    task.status = "failed"
                    self.tasks.save(task)
                    report = CompletionReport(False, "Repeated duplicate action loop detected")
                    self._emit("done", passed=False, status=task.status, reason=report.reason)
                    return False, task, report
                messages.append({"role": "user", "content": "Duplicate action detected; choose a different next step or finish."})
                continue
            seen_actions.add(sig)
            task.tool_calls += 1
            self._emit("tool_start", action=act, arguments=args, reason=reason)
            ok_flag = True
            try:
                if act == "read_file":
                    out = self.toolbox.read_file(args["path"])[: self.limits.max_output_chars]
                elif act == "write_file":
                    rel = self.toolbox.write_file(args["path"], args["content"])
                    out = f"Wrote {rel}"
                elif act == "run_tests":
                    res = self.toolbox.run_tests()
                    ok_flag = res.returncode == 0
                    out = f"returncode={res.returncode}\n{res.stdout}\n{res.stderr}"[: self.limits.max_output_chars]
                else:
                    ok_flag = False
                    out = "Unsupported action"
            except SecurityError as exc:
                task.status = "failed"
                self.tasks.save(task)
                report = CompletionReport(False, f"Security blocked: {exc}")
                self._emit("tool_done", action=act, arguments=args, reason=reason, ok=False, output=report.reason)
                self._emit("done", passed=False, status=task.status, reason=report.reason)
                return False, task, report
            except Exception as exc:
                ok_flag = False
                out = f"Error: {exc}"

            self._emit("tool_done", action=act, arguments=args, reason=reason, ok=ok_flag, output=out)
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": f"Tool result:\n{out}"})
            self.tasks.save(task)

        report = self.checker.verify(require_tests=require_tests)
        task.status = "completed" if report.completed else "failed"
        self.tasks.save(task)
        self.memory.remember("episodic", f"Task '{description}': {report.reason}", verified=report.completed)
        self._emit("done", passed=report.completed, status=task.status, reason=report.reason)
        return report.completed, task, report
