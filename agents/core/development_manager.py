"""Autonomous software development manager, requirement analysis, dependency inspection, and self-correction."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from agent_tools import SafeToolbox
from agents.core.coding_intelligence import CodeReviewEngine, DebuggingEngine, RegressionDetector, RepoIntelligence
from permission_manager.core.permission_registry import PermissionManager


@dataclass
class RequirementAnalysis:
    request: str
    requirements: List[str]
    acceptance_criteria: List[str]
    ambiguous: bool = False


class RequirementAnalyzer:
    """Extracts structured requirements and flags ambiguous requests."""

    def analyze(self, request: str) -> RequirementAnalysis:
        clean = request.strip()
        if len(clean) < 8:
            return RequirementAnalysis(request=clean, requirements=[], acceptance_criteria=[], ambiguous=True)
        reqs = [s.strip() for s in clean.replace(";", ".").split(".") if s.strip()]
        criteria = [f"Verify: {r}" for r in reqs] + ["All tests pass without regression"]
        return RequirementAnalysis(request=clean, requirements=reqs, acceptance_criteria=criteria, ambiguous=False)


class DependencyInspector:
    """Inspects Python/Node dependency manifests without installing packages."""

    def inspect(self, root_dir: str) -> Dict[str, List[str]]:
        deps: Dict[str, List[str]] = {"python": [], "node": []}
        req_path = os.path.join(root_dir, "requirements.txt")
        if os.path.exists(req_path):
            with open(req_path, "r", encoding="utf-8", errors="replace") as f:
                deps["python"] = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        pkg_path = os.path.join(root_dir, "package.json")
        if os.path.exists(pkg_path):
            try:
                with open(pkg_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                deps["node"] = sorted(data.get("dependencies", {}).keys())
            except Exception:
                pass
        return deps


@dataclass
class DeliveryReport:
    request: str
    success: bool
    files_modified: List[str] = field(default_factory=list)
    attempts: int = 0
    review_approved: bool = False
    regressed: bool = False
    notes: str = ""


class SelfCorrectionEngine:
    """Bounded self-correction loop (default 3, max 5 attempts)."""

    def __init__(self, toolbox: SafeToolbox, max_attempts: int = 3):
        self.toolbox = toolbox
        self.max_attempts = min(max(1, max_attempts), 5)
        self.debugger = DebuggingEngine(toolbox)
        self.attempt_history: List[str] = []

    def run_with_correction(self, fix_cb: Callable[[int, str], Dict[str, str]]) -> tuple[bool, int, List[str]]:
        modified: List[str] = []
        for attempt in range(1, self.max_attempts + 1):
            diag = self.debugger.diagnose()
            if not diag.reproduced:
                return True, attempt - 1, modified
            if diag.output in self.attempt_history:
                return False, attempt, modified
            self.attempt_history.append(diag.output)
            edits = fix_cb(attempt, diag.root_cause)
            if not edits:
                return False, attempt, modified
            _, written = self.toolbox.multi_file_edit(edits)
            modified.extend(written)
        final_diag = self.debugger.diagnose()
        return not final_diag.reproduced, self.max_attempts, modified


class AutonomousDevelopmentManager:
    """Coordinates requirement analysis, review, self-correction, and QA delivery."""

    def __init__(
        self,
        root_dir: str,
        permissions: Optional[PermissionManager] = None,
        max_correction_attempts: int = 3,
    ):
        self.root_dir = os.path.realpath(root_dir)
        self.permissions = permissions or PermissionManager(approval_cb=lambda _: True)
        self.toolbox = SafeToolbox(self.root_dir)
        self.analyzer = RequirementAnalyzer()
        self.deps = DependencyInspector()
        self.repo = RepoIntelligence(self.root_dir)
        self.reviewer = CodeReviewEngine()
        self.corrector = SelfCorrectionEngine(self.toolbox, max_attempts=max_correction_attempts)
        self.regression = RegressionDetector(self.toolbox)

    def execute(
        self,
        request: str,
        proposed_changes: Dict[str, str],
        fix_cb: Optional[Callable[[int, str], Dict[str, str]]] = None,
    ) -> DeliveryReport:
        req = self.analyzer.analyze(request)
        if req.ambiguous:
            return DeliveryReport(request=request, success=False, notes="Ambiguous or empty request")

        review = self.reviewer.review_changes(proposed_changes)
        if not review.approved:
            return DeliveryReport(request=request, success=False, review_approved=False, notes="; ".join(review.issues))

        if not self.permissions.check("modify_files", actor="agent"):
            return DeliveryReport(request=request, success=False, review_approved=True, notes="Permission denied: modify_files")

        baseline = self.toolbox.run_tests().returncode == 0
        _, modified = self.toolbox.multi_file_edit(proposed_changes)

        attempts = 0
        passed = self.toolbox.run_tests().returncode == 0
        if not passed and fix_cb is not None:
            passed, attempts, extra_mod = self.corrector.run_with_correction(fix_cb)
            modified.extend(extra_mod)

        reg = self.regression.check(baseline_passed=baseline)
        return DeliveryReport(
            request=request,
            success=passed and not reg["regressed"],
            files_modified=sorted(set(modified)),
            attempts=attempts,
            review_approved=True,
            regressed=reg["regressed"],
            notes="Completed" if passed else "Tests failed after bounded correction",
        )
