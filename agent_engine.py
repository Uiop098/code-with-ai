"""Autonomous execution engine, verification, failure classification, and recovery."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from agent_core import CodingAgent, ExecutionPlan, PlanStep
from agent_tools import CommandResult


@dataclass
class VerificationResult:
    passed: bool
    reason: str
    command: List[str] = field(default_factory=list)
    cwd: str = ""
    returncode: int = -1
    stdout: str = ""
    stderr: str = ""


class VerificationEngine:
    """Strict post-execution verification: never treats missing tests or non-zero exit codes as success."""

    def verify_tests(self, result: CommandResult) -> VerificationResult:
        if result.returncode == 5:
            return VerificationResult(
                passed=False,
                reason="No tests were collected (pytest exit code 5)",
                command=result.command,
                cwd=result.cwd,
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        if result.returncode != 0:
            return VerificationResult(
                passed=False,
                reason=f"Tests failed with exit code {result.returncode}",
                command=result.command,
                cwd=result.cwd,
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        combined = f"{result.stdout}\n{result.stderr}".lower()
        if "no tests ran" in combined or "ran 0 tests" in combined:
            return VerificationResult(
                passed=False,
                reason="Test runner executed 0 tests",
                command=result.command,
                cwd=result.cwd,
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        return VerificationResult(
            passed=True,
            reason="All tests passed",
            command=result.command,
            cwd=result.cwd,
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )


@dataclass
class ExecutionState:
    task: str
    completed_steps: List[int] = field(default_factory=list)
    checkpoints: List[str] = field(default_factory=list)
    retries: int = 0
    status: str = "running"  # running | completed | failed | interrupted


class AutonomousEngine:
    """Runs plans with state persistence, failure classification, recovery, and rollback."""

    STATE_FILE = ".code_ai_state.json"

    def __init__(self, agent: CodingAgent, max_retries: int = 2):
        self.agent = agent
        self.max_retries = max_retries
        self.verifier = VerificationEngine()
        self.state_path = os.path.join(self.agent.toolbox.root_dir, self.STATE_FILE)

    def save_state(self, state: ExecutionState) -> None:
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(asdict(state), f, indent=2)

    def load_state(self) -> Optional[ExecutionState]:
        if not os.path.exists(self.state_path):
            return None
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return ExecutionState(**data)
        except Exception:
            return None

    def classify_failure(self, output: str) -> str:
        low = output.lower()
        if "syntaxerror" in low or "indentationerror" in low:
            return "syntax_error"
        if "modulenotfounderror" in low or "importerror" in low:
            return "import_error"
        if "assertionerror" in low or "failed" in low:
            return "test_failure"
        return "runtime_error"

    def run(self, task: str, resume: bool = False) -> Tuple[bool, ExecutionState, Optional[VerificationResult]]:
        plan: ExecutionPlan = self.agent.plan_task(task)
        state = self.load_state() if resume else None
        if state is None or state.task != task:
            state = ExecutionState(task=task)

        for idx, step in enumerate(plan.steps):
            if idx in state.completed_steps:
                continue
            out = self.agent.execute_step(step)
            if "checkpoint" in out:
                state.checkpoints.append(out["checkpoint"])
            if out.get("status") == "failed":
                if state.retries < self.max_retries:
                    state.retries += 1
                    self.save_state(state)
                    continue
                state.status = "failed"
                self.save_state(state)
                for cid in reversed(state.checkpoints):
                    try:
                        self.agent.toolbox.checkpoints.rollback(cid)
                    except Exception:
                        pass
                return False, state, None
            state.completed_steps.append(idx)
            self.save_state(state)

        test_res = self.agent.toolbox.run_tests()
        ver = self.verifier.verify_tests(test_res)
        state.status = "completed" if ver.passed else "failed"
        self.save_state(state)
        if not ver.passed:
            for cid in reversed(state.checkpoints):
                try:
                    self.agent.toolbox.checkpoints.rollback(cid)
                except Exception:
                    pass
        return ver.passed, state, ver
