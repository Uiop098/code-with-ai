"""Scoped custom rules engine with deterministic precedence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


SCOPE_PRECEDENCE = {
    "security": 100,
    "global": 80,
    "project": 60,
    "agent": 40,
    "workflow": 30,
    "task": 20,
    "tool": 10,
}


@dataclass
class Rule:
    name: str
    scope: str
    description: str
    priority: int = 50
    enabled: bool = True
    restricted: str = ""
    required: str = ""


class RuleEngine:
    """Manages scoped rules; security rules cannot be overridden."""

    def __init__(self):
        self.rules: Dict[str, Rule] = {
            "no_path_escape": Rule(
                name="no_path_escape",
                scope="security",
                description="Block file access outside workspace",
                priority=100,
                restricted="path_traversal",
            )
        }

    def add_rule(self, rule: Rule) -> None:
        if rule.scope not in SCOPE_PRECEDENCE:
            raise ValueError(f"Invalid scope: {rule.scope}")
        existing = self.rules.get(rule.name)
        if existing and existing.scope == "security" and rule.scope != "security":
            raise PermissionError("Cannot override a security rule")
        self.rules[rule.name] = rule

    def set_enabled(self, name: str, enabled: bool) -> None:
        rule = self.rules.get(name)
        if not rule:
            raise KeyError(f"Unknown rule: {name}")
        if rule.scope == "security" and not enabled:
            raise PermissionError("Cannot disable a security rule")
        rule.enabled = enabled

    def active_rules(self, scope: Optional[str] = None) -> List[Rule]:
        items = [r for r in self.rules.values() if r.enabled and (scope is None or r.scope == scope)]
        items.sort(key=lambda r: (-SCOPE_PRECEDENCE[r.scope], -r.priority, r.name))
        return items
