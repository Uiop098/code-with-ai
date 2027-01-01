"""Dynamic command registry integrating agents, memory, rules, permissions, and updates."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from agent_memory.core.memory_manager import MemoryManager
from agents.core.agent_registry import AgentRegistry
from command_system.core.custom_command_manager import CustomCommandManager
from permission_manager.core.permission_registry import PermissionManager
from rules_engine.core.rule_engine import RuleEngine
from update_manager.core.update_checker import UpdateChecker
from update_manager.core.version_manager import VersionManager


@dataclass
class CommandMeta:
    name: str
    description: str
    usage: str = ""
    aliases: List[str] = field(default_factory=list)
    category: str = "general"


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
            "/effort": self._cmd_effort,
            "/context": self._cmd_context,
            "/session": self._cmd_session,
        }
        self.meta: Dict[str, CommandMeta] = {
            "/help": CommandMeta("/help", "Show available commands or help for a command", "/help [cmd]", ["/?"]),
            "/version": CommandMeta("/version", "Show application version and Git revision", "/version"),
            "/update": CommandMeta("/update", "Check for application updates", "/update"),
            "/config": CommandMeta("/config", "Show active configuration summary", "/config"),
            "/doctor": CommandMeta("/doctor", "Diagnose environment and repository state", "/doctor"),
            "/project": CommandMeta("/project", "Show current project path", "/project"),
            "/agents": CommandMeta("/agents", "List registered agent roles", "/agents"),
            "/skills": CommandMeta("/skills", "List available agent skills", "/skills"),
            "/rules": CommandMeta("/rules", "List active rules", "/rules"),
            "/permissions": CommandMeta("/permissions", "Manage or inspect permissions", "/permissions [grant|revoke]"),
            "/memory": CommandMeta("/memory", "Inspect or search project memory", "/memory [search <q>]"),
            "/commands": CommandMeta("/commands", "List built-in and custom commands", "/commands"),
            "/effort": CommandMeta("/effort", "Show or set reasoning effort", "/effort [low|medium|high|extra-high|show]"),
            "/context": CommandMeta("/context", "Show or set model context window", "/context [show|set <tokens>|usage]"),
            "/session": CommandMeta("/session", "Manage persistent terminal sessions", "/session [list|latest]"),
        }
        self.current_effort: str = "medium"
        self.context_window: int = 32768

    def suggest(self, prefix: str) -> List[CommandMeta]:
        """Return inert command suggestions matching prefix or substring (never executes)."""
        p = prefix.strip().lower()
        if not p.startswith("/"):
            return []
        exact_prefix = [m for k, m in sorted(self.meta.items()) if k.startswith(p) or any(a.startswith(p) for a in m.aliases)]
        if exact_prefix:
            return exact_prefix
        return [m for k, m in sorted(self.meta.items()) if p.lstrip("/") in k]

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

    def _cmd_help(self, args: List[str]) -> str:
        if args:
            target = args[0] if args[0].startswith("/") else f"/{args[0]}"
            m = self.meta.get(target)
            if m:
                return f"{m.name} — {m.description} | Usage: {m.usage}"
            return f"No help found for '{target}'."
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

    def _cmd_update(self, args: List[str]) -> str:
        sub = args[0].lower() if args else "status"
        if sub == "help":
            return "Usage: /update [check|status|notes|now|skip|help]"
        res = self.updates.check(force=(sub == "check"))
        if sub == "notes":
            return f"Release notes ({res.latest_version}):\n{res.release_notes or 'No release notes.'}"
        if sub == "skip" and res.latest_version:
            self.updates.skip_version(res.latest_version)
            return f"Skipped version {res.latest_version}."
        if sub == "now":
            return f"Update to {res.latest_version} requires confirmation via UpdateInstaller or ./scripts/update.sh."
        return f"Update status: {res.status} (current={res.current_version}, latest={res.latest_version})"

    def _cmd_config(self, _: List[str]) -> str:
        return f"Root: {self.root_dir} | Rules: {len(self.rules.active_rules())} | Permissions: {len(self.permissions.permissions)}"

    def _cmd_doctor(self, _: List[str]) -> str:
        git = self.versions.get_git_info()
        return f"Doctor OK | branch={git.branch} | dirty={git.dirty} | memory_records={len(self.memory.export_json())}"

    def _cmd_project(self, _: List[str]) -> str:
        return f"Project: {self.root_dir}"

    def _cmd_effort(self, args: List[str]) -> str:
        valid = ("low", "medium", "high", "extra-high")
        if not args or args[0] == "show":
            return f"Current reasoning effort: {self.current_effort} (supported: {', '.join(valid)})"
        lvl = args[0].lower()
        if lvl not in valid:
            return f"Invalid effort '{lvl}'. Choose from: {', '.join(valid)}"
        self.current_effort = lvl
        return f"Reasoning effort set to: {self.current_effort}"

    def _cmd_context(self, args: List[str]) -> str:
        if not args or args[0] in ("show", "usage"):
            return f"Configured context: {self.context_window} tokens"
        if args[0] == "set" and len(args) >= 2 and args[1].isdigit():
            self.context_window = int(args[1])
            return f"Context window set to: {self.context_window} tokens"
        return "Usage: /context [show|set <tokens>|usage]"

    def _cmd_session(self, args: List[str]) -> str:
        from session_manager import SessionManager
        sm = SessionManager()
        if args and args[0] == "list":
            sessions = sm.list_sessions()
            return f"Saved sessions: {len(sessions)}"
        latest = sm.latest()
        return f"Latest session: {latest.session_id}" if latest else "No saved sessions."
