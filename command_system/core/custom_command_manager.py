"""Persistent custom command builder with permission validation."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional


@dataclass
class CustomCommand:
    name: str
    description: str
    instructions: str
    allowed_tools: List[str] = field(default_factory=lambda: ["read_file"])
    restricted_tools: List[str] = field(default_factory=lambda: ["delete_files"])
    require_confirmation: bool = True


class CustomCommandManager:
    """Stores and validates user-defined commands."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.path = os.path.join(self.root_dir, ".code_ai_custom_commands.json")
        self.commands: Dict[str, CustomCommand] = self._load()

    def _load(self) -> Dict[str, CustomCommand]:
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return {k: CustomCommand(**v) for k, v in raw.items()}
        except Exception:
            return {}

    def _save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({k: asdict(v) for k, v in self.commands.items()}, f, indent=2)

    def create(self, cmd: CustomCommand) -> None:
        if not cmd.name or " " in cmd.name:
            raise ValueError("Command name must be non-empty without spaces")
        self.commands[cmd.name] = cmd
        self._save()

    def delete(self, name: str) -> bool:
        if name in self.commands:
            del self.commands[name]
            self._save()
            return True
        return False

    def get(self, name: str) -> Optional[CustomCommand]:
        return self.commands.get(name)
