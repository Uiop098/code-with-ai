"""Agent role and skill registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class SkillSpec:
    name: str
    description: str
    input_contract: str
    output_contract: str
    validation: str
    failure_handling: str


@dataclass
class RoleSpec:
    name: str
    description: str
    skills: List[str] = field(default_factory=list)
    max_context_chars: int = 8000


class AgentRegistry:
    """Discovers and manages agent roles and skills."""

    def __init__(self):
        self.roles: Dict[str, RoleSpec] = {}
        self.skills: Dict[str, SkillSpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        default_skills = [
            SkillSpec("project_analysis", "Inspect repository structure and dependencies", "root_dir, query", "architecture_summary, files", "Non-empty file list", "Fallback to root scan"),
            SkillSpec("code_generation", "Create or update source files", "path, spec", "written_files, diff", "Syntax check passes", "Rollback checkpoint"),
            SkillSpec("bug_fixing", "Diagnose and patch defects", "error_log, target_files", "patch, test_result", "Tests pass", "Rollback on failure"),
            SkillSpec("test_repair", "Fix failing tests without weakening assertions", "test_output", "repaired_files", "pytest/unittest exit 0", "Rollback on failure"),
            SkillSpec("security_audit", "Verify workspace boundaries and secret redaction", "root_dir", "audit_report", "Zero traversal/secrets", "Block unsafe action"),
        ]
        for s in default_skills:
            self.skills[s.name] = s

        default_roles = [
            RoleSpec("planner", "Decomposes tasks into bounded steps", ["project_analysis"]),
            RoleSpec("coder", "Implements multi-file changes", ["code_generation", "bug_fixing"]),
            RoleSpec("tester", "Runs and repairs test suites", ["test_repair"]),
            RoleSpec("reviewer", "Audits diffs and security boundaries", ["security_audit"]),
            RoleSpec("debugger", "Classifies tracebacks and recovers", ["bug_fixing", "test_repair"]),
        ]
        for r in default_roles:
            self.roles[r.name] = r

    def get_role(self, name: str) -> Optional[RoleSpec]:
        return self.roles.get(name)

    def get_skill(self, name: str) -> Optional[SkillSpec]:
        return self.skills.get(name)

    def list_roles(self) -> List[str]:
        return sorted(self.roles.keys())

    def list_skills(self) -> List[str]:
        return sorted(self.skills.keys())
