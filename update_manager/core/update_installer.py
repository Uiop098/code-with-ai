"""Safe update installation with pre-checks, backup, confirmation, and rollback."""

from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass
from typing import Callable, Optional

from update_manager.core.version_manager import VersionManager


@dataclass
class UpdateInstallResult:
    success: bool
    message: str
    backup_dir: Optional[str] = None
    rolled_back: bool = False


class UpdateInstaller:
    """Safely applies updates without destructive git commands or overwriting user data."""

    PRESERVED_FILES = {".code_ai_memory.db", ".code_ai_index.json", ".code_ai_memory.json", ".code_ai_update_state.json"}

    def __init__(self, root_dir: str, confirm_cb: Optional[Callable[[str], bool]] = None):
        self.root_dir = os.path.realpath(root_dir)
        self.vm = VersionManager(self.root_dir)
        self.confirm_cb = confirm_cb

    def create_backup(self) -> str:
        bdir = os.path.join(self.root_dir, ".code_ai_update_backups", str(int(time.time() * 1000)))
        os.makedirs(bdir, exist_ok=True)
        for fname in ("VERSION", "code_with_ai.py"):
            src = os.path.join(self.root_dir, fname)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(bdir, fname))
        return bdir

    def rollback(self, backup_dir: str) -> None:
        if not os.path.isdir(backup_dir):
            raise FileNotFoundError(f"Backup directory not found: {backup_dir}")
        for fname in os.listdir(backup_dir):
            if fname in self.PRESERVED_FILES:
                continue
            shutil.copy2(os.path.join(backup_dir, fname), os.path.join(self.root_dir, fname))

    def install(
        self,
        target_version: str,
        apply_fn: Callable[[], bool],
    ) -> UpdateInstallResult:
        git_info = self.vm.get_git_info()
        if git_info.dirty:
            return UpdateInstallResult(
                success=False,
                message="Blocked: working tree has uncommitted changes or untracked files.",
            )
        if not self.confirm_cb or not self.confirm_cb(f"Apply update to {target_version}?"):
            return UpdateInstallResult(success=False, message="Update cancelled: explicit confirmation required.")

        backup_dir = self.create_backup()
        try:
            ok = apply_fn()
            if not ok:
                self.rollback(backup_dir)
                return UpdateInstallResult(
                    success=False,
                    message="Update verification failed; rolled back.",
                    backup_dir=backup_dir,
                    rolled_back=True,
                )
            return UpdateInstallResult(success=True, message=f"Updated to {target_version}", backup_dir=backup_dir)
        except Exception as exc:
            self.rollback(backup_dir)
            return UpdateInstallResult(
                success=False,
                message=f"Update error ({exc}); rolled back.",
                backup_dir=backup_dir,
                rolled_back=True,
            )
