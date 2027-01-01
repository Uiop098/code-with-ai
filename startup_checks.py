"""Non-blocking, offline-safe startup diagnostics."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import List, Optional

from agent_model_config import ModelConfigManager
from session_manager import SessionManager
from update_manager.core.update_checker import UpdateChecker
from update_manager.core.version_manager import VersionManager


@dataclass
class DiagnosticItem:
    name: str
    ok: bool
    detail: str


class StartupDiagnostics:
    """Runs lightweight startup checks without modifying files or calling paid APIs."""

    def __init__(self, root_dir: str, offline: bool = False, update_checker: Optional[UpdateChecker] = None):
        self.root_dir = os.path.realpath(root_dir)
        self.offline = offline
        self.update_checker = update_checker or UpdateChecker(self.root_dir)

    def run(self) -> List[DiagnosticItem]:
        items: List[DiagnosticItem] = []
        vm = VersionManager(self.root_dir)
        items.append(DiagnosticItem("Application version", True, f"v{vm.get_current_version()}"))
        items.append(DiagnosticItem("Python runtime", sys.version_info >= (3, 10), sys.version.split()[0]))

        try:
            mcm = ModelConfigManager(self.root_dir)
            items.append(DiagnosticItem("Model registry", True, f"{len(mcm.models)} model(s)"))
        except Exception as exc:
            items.append(DiagnosticItem("Model registry", False, str(exc)))

        try:
            sm = SessionManager()
            items.append(DiagnosticItem("Session storage", os.path.isdir(sm.sessions_dir), sm.sessions_dir))
        except Exception as exc:
            items.append(DiagnosticItem("Session storage", False, str(exc)))

        if self.offline:
            items.append(DiagnosticItem("Update check", True, "Skipped (offline mode)"))
        else:
            res = self.update_checker.check()
            items.append(DiagnosticItem("Update check", res.status != "unavailable", res.status))
        return items
