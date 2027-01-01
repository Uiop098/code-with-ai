"""Repository intelligence, debugging, code review, and regression detection."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from agent_core import parse_traceback_locations
from agent_index import ProjectIndex, redact_secrets
from agent_tools import SafeToolbox


EXCLUDED_DIRS = {".git", "node_modules", "vendor", "__pycache__", ".venv", "venv", ".pytest_cache"}
CONFIG_FILES = {"pyproject.toml", "setup.py", "requirements.txt", "package.json", "VERSION"}


@dataclass
class RepoOverview:
    languages: Dict[str, int]
    configs: List[str]
    test_dirs: List[str]
    entry_points: List[str]


class RepoIntelligence:
    """Discovers repository structure, languages, configs, and symbols."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.index = ProjectIndex(self.root_dir)

    def analyze(self) -> RepoOverview:
        self.index.update()
        langs: Dict[str, int] = {}
        configs: List[str] = []
        test_dirs: set[str] = set()
        entry_points: List[str] = []

        for dirpath, dirnames, filenames in os.walk(self.root_dir):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]
            rel_dir = os.path.relpath(dirpath, self.root_dir)
            if "test" in rel_dir.lower() and rel_dir != ".":
                test_dirs.add(rel_dir)
            for fname in filenames:
                rel = os.path.relpath(os.path.join(dirpath, fname), self.root_dir)
                ext = os.path.splitext(fname)[1].lower()
                if ext:
                    langs[ext] = langs.get(ext, 0) + 1
                if fname in CONFIG_FILES:
                    configs.append(rel)
                if fname in ("main.py", "app.py", "code_with_ai.py"):
                    entry_points.append(rel)

        return RepoOverview(
            languages=langs,
            configs=sorted(configs),
            test_dirs=sorted(test_dirs),
            entry_points=sorted(entry_points),
        )


@dataclass
class DebugDiagnosis:
    reproduced: bool
    root_cause: str
    locations: List[Tuple[str, int]] = field(default_factory=list)
    output: str = ""


class DebuggingEngine:
    """Reproduces test failures, parses tracebacks, and classifies root causes."""

    def __init__(self, toolbox: SafeToolbox):
        self.toolbox = toolbox

    def diagnose(self, target: Optional[str] = None) -> DebugDiagnosis:
        res = self.toolbox.run_tests(target=target)
        combined = f"{res.stdout}\n{res.stderr}"
        if res.returncode == 0:
            return DebugDiagnosis(reproduced=False, root_cause="none", output=combined)
        locs = parse_traceback_locations(combined)
        low = combined.lower()
        if "syntaxerror" in low:
            cause = "syntax_error"
        elif "importerror" in low or "modulenotfounderror" in low:
            cause = "import_error"
        elif "assertionerror" in low or "assert " in low:
            cause = "assertion_failure"
        else:
            cause = "runtime_error"
        return DebugDiagnosis(reproduced=True, root_cause=cause, locations=locs, output=combined)


@dataclass
class ReviewReport:
    approved: bool
    issues: List[str] = field(default_factory=list)


class CodeReviewEngine:
    """Reviews proposed file contents for secrets, syntax errors, and destructive tokens."""

    def review_changes(self, changes: Dict[str, str]) -> ReviewReport:
        issues: List[str] = []
        for path, content in changes.items():
            if redact_secrets(content) != content:
                issues.append(f"Potential hardcoded secret in {path}")
            if any(tok in content for tok in SafeToolbox.DESTRUCTIVE_TOKENS):
                issues.append(f"Destructive command token in {path}")
            if path.endswith(".py"):
                try:
                    ast.parse(content, filename=path)
                except SyntaxError as exc:
                    issues.append(f"SyntaxError in {path}:{exc.lineno}: {exc.msg}")
        return ReviewReport(approved=len(issues) == 0, issues=issues)


class RegressionDetector:
    """Compares before/after test outcomes to detect regressions."""

    def __init__(self, toolbox: SafeToolbox):
        self.toolbox = toolbox

    def check(self, baseline_passed: bool) -> Dict[str, bool]:
        res = self.toolbox.run_tests()
        current_passed = res.returncode == 0
        regressed = baseline_passed and not current_passed
        return {"baseline_passed": baseline_passed, "current_passed": current_passed, "regressed": regressed}
