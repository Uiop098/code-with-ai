"""Independent completion verification for autonomous tasks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from agent_engine import VerificationEngine, VerificationResult
from agent_tools import SafeToolbox


@dataclass
class CompletionReport:
    completed: bool
    reason: str
    verification: Optional[VerificationResult] = None


class CompletionChecker:
    """Verifies task acceptance criteria independently of model claims."""

    def __init__(self, toolbox: SafeToolbox):
        self.toolbox = toolbox
        self.verifier = VerificationEngine()

    def verify(self, require_tests: bool = True) -> CompletionReport:
        if not require_tests:
            return CompletionReport(completed=True, reason="No test requirement specified")
        res = self.toolbox.run_tests()
        ver = self.verifier.verify_tests(res)
        return CompletionReport(completed=ver.passed, reason=ver.reason, verification=ver)
