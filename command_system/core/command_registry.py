"""Dynamic command registry integrating agents, memory, rules, permissions, and updates."""

from __future__ import annotations

from typing import Callable, Dict, List

from agent_memory.core.memory_manager import MemoryManager
from agents.core.agent_registry import AgentRegistry
from command_system.core.custom_command_manager import CustomCommandManager
from permission_manager.core.permission_registry import PermissionManager
from rules_engine.core.rule_engine import RuleEngine
from update_manager.core.update_checker import UpdateChecker
from update_manager.core.version_manager import VersionManager


class CommandRegistry:
    """Dispatches built-in and custom slash commands against live subsystems."""

    def __init__(
        self,
        root_dir: str,
        permissions: PermissionManager | None = None,
        rules: RuleEngine | None = None,
    ):
        self.root_dir = root_dir
        self.agents = AgentRegistry()
        self.memory = MemoryManager(root_dir)
        self.versions = VersionManager(root_dir)
        self.updates = UpdateChecker(root_dir)
        self.permissions = permissions or PermissionManager()
        self.rules = rules or RuleEngine()
        self.custom = CustomCommandManager(root_dir)
        self._handlers: Dict[str, Callable[[List[str]], str]] = {
            "/help": self._cmd_help,
            "/version": self._cmd_version,
            "/update": self._cmd_update,
            "/config": self._cmd_config,
            "/doctor": self._cmd_doctor,
            "/project": self._cmd_project,
            "/agents": self._cmd_agents,
            "/skills": self._cmd_skills,
            "/rules": self._cmd_rules,
            "/permissions": self._cmd_permissions,
            "/memory": self._cmd_memory,
            "/commands": self._cmd_commands,
        }

    def execute(self, raw_input: str) -> str:
        parts = raw_input.strip().split()
        if not parts:
            return "Empty command. Try /help."
        cmd = parts[0].lower()
        args = parts[1:]
        if cmd in self._handlers:
            return self._handlers[cmd](args)
        custom_name = cmd.lstrip("/")
        custom_cmd = self.custom.get(custom_name)
        if custom_cmd:
            return f"Custom command '{custom_cmd.name}': {custom_cmd.description}"
        return f"Unknown command '{cmd}'. Type /help for available commands."

    def _cmd_help(self, _: List[str]) -> str:
        return "Available commands: " + ", ".join(sorted(self._handlers.keys()))

    def _cmd_version(self, _: List[str]) -> str:
        git = self.versions.get_git_info()
        return f"v{self.versions.get_current_version()} ({git.branch}@{git.commit})"

    def _cmd_agents(self, _: List[str]) -> str:
        return "Agents: " + ", ".join(self.agents.list_roles())

    def _cmd_skills(self, _: List[str]) -> str:
        return "Skills: " + ", ".join(self.agents.list_skills())

    def _cmd_rules(self, _: List[str]) -> str:
        return "Active rules: " + ", ".join(r.name for r in self.rules.active_rules())

    def _cmd_permissions(self, args: List[str]) -> str:
        if len(args) >= 3 and args[0] == "grant":
            self.permissions.grant(args[1], args[2], actor="user")
            return f"Granted {args[1]}={args[2]}"
        if len(args) >= 2 and args[0] == "revoke":
            self.permissions.revoke(args[1], actor="user")
            return f"Revoked {args[1]}"
        return f"Permissions: {len(self.permissions.permissions)} categories"

    def _cmd_memory(self, args: List[str]) -> str:
        if len(args) >= 2 and args[0] == "search":
            hits = self.memory.retrieve(" ".join(args[1:]))
            return f"Found {len(hits)} memory record(s)"
        return f"Memory records: {len(self.memory.export_json())}"

    def _cmd_commands(self, _: List[str]) -> str:
        custom_names = sorted(self.custom.commands.keys())
        return f"Built-in: {len(self._handlers)} | Custom: {custom_names}"

    def _cmd_update(self, _: List[str]) -> str:
        res = self.updates.check()
        return f"Update status: {res.status} (current={res.current_version}, latest={res.latest_version})"

    def _cmd_config(self, _: List[str]) -> str:
        return f"Root: {self.root_dir} | Rules: {len(self.rules.active_rules())} | Permissions: {len(self.permissions.permissions)}"

    def _cmd_doctor(self, _: List[str]) -> str:
        git = self.versions.get_git_info()
        return f"Doctor OK | branch={git.branch} | dirty={git.dirty} | memory_records={len(self.memory.export_json())}"

    def _cmd_project(self, _: List[str]) -> str:
        return f"Project: {self.root_dir}"
