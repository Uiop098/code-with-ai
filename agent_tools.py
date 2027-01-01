"""Safe file, checkpoint, command, and test execution tools."""

from __future__ import annotations

import difflib
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple


class SecurityError(PermissionError):
    """Raised on path traversal or unauthorized destructive operations."""


@dataclass
class CommandResult:
    command: List[str]
    cwd: str
    returncode: int
    stdout: str
    stderr: str


class CheckpointManager:
    """Manages multi-file checkpoints and rollback."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.checkpoint_dir = os.path.join(self.root_dir, ".code_ai_checkpoints")

    def create_checkpoint(self, rel_paths: List[str], label: str = "auto") -> str:
        os.makedirs(self.checkpoint_dir, exist_ok=True)
        cid = f"{int(time.time() * 1000)}_{label}"
        cdir = os.path.join(self.checkpoint_dir, cid)
        os.makedirs(cdir, exist_ok=True)
        manifest: Dict[str, bool] = {}
        for rel in rel_paths:
            full = os.path.realpath(os.path.join(self.root_dir, rel))
            if os.path.commonpath([self.root_dir, full]) != self.root_dir:
                raise SecurityError(f"Path outside workspace: {rel}")
            existed = os.path.exists(full)
            manifest[rel] = existed
            if existed:
                dest = os.path.join(cdir, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(full, dest)
        with open(os.path.join(cdir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        return cid

    def rollback(self, checkpoint_id: Optional[str] = None) -> List[str]:
        if not os.path.isdir(self.checkpoint_dir):
            raise FileNotFoundError("No checkpoints directory found")
        if checkpoint_id is None:
            entries = sorted(os.listdir(self.checkpoint_dir))
            if not entries:
                raise FileNotFoundError("No checkpoints available")
            checkpoint_id = entries[-1]
        cdir = os.path.join(self.checkpoint_dir, checkpoint_id)
        manifest_path = os.path.join(cdir, "manifest.json")
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
            if not isinstance(manifest, dict):
                raise ValueError("Invalid manifest format")
        except Exception as exc:
            raise ValueError(f"Corrupted checkpoint {checkpoint_id}: {exc}") from exc

        restored: List[str] = []
        for rel, existed in manifest.items():
            full = os.path.realpath(os.path.join(self.root_dir, rel))
            if os.path.commonpath([self.root_dir, full]) != self.root_dir:
                raise SecurityError(f"Path outside workspace in checkpoint: {rel}")
            if existed:
                src = os.path.join(cdir, rel)
                if not os.path.exists(src):
                    raise ValueError(f"Corrupted checkpoint: missing backup for {rel}")
                os.makedirs(os.path.dirname(full), exist_ok=True)
                shutil.copy2(src, full)
            else:
                if os.path.exists(full):
                    os.remove(full)
            restored.append(rel)
        return restored


class SafeToolbox:
    """Sandboxed file, diff, git, and test-runner operations."""

    DESTRUCTIVE_TOKENS = ("rm -rf", "mkfs", "dd if=", "shutdown", "reboot", ":(){", "git reset --hard", "git push --force")

    def __init__(self, root_dir: str, approval_cb: Optional[Callable[[str], bool]] = None):
        self.root_dir = os.path.realpath(root_dir)
        self.checkpoints = CheckpointManager(self.root_dir)
        self.approval_cb = approval_cb

    def resolve_safe_path(self, path: str) -> str:
        if os.path.isabs(path):
            candidate = os.path.realpath(path)
        else:
            candidate = os.path.realpath(os.path.join(self.root_dir, path))
        if os.path.commonpath([self.root_dir, candidate]) != self.root_dir:
            raise SecurityError(f"Access denied outside workspace: {path}")
        return candidate

    def read_file(self, path: str) -> str:
        full = self.resolve_safe_path(path)
        with open(full, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def write_file(self, path: str, content: str) -> str:
        full = self.resolve_safe_path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.relpath(full, self.root_dir)

    def unified_diff_preview(self, path: str, new_content: str) -> str:
        full = self.resolve_safe_path(path)
        old_lines = self.read_file(path).splitlines(keepends=True) if os.path.exists(full) else []
        new_lines = new_content.splitlines(keepends=True)
        rel = os.path.relpath(full, self.root_dir)
        return "".join(difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{rel}", tofile=f"b/{rel}"))

    def multi_file_edit(self, edits: Dict[str, str]) -> Tuple[str, List[str]]:
        """Atomically checkpoint and apply multiple file edits; rollback on failure."""
        rel_paths = [os.path.relpath(self.resolve_safe_path(p), self.root_dir) for p in edits]
        cid = self.checkpoints.create_checkpoint(rel_paths, label="multifile")
        try:
            written = [self.write_file(p, content) for p, content in edits.items()]
            return cid, written
        except Exception:
            self.checkpoints.rollback(cid)
            raise

    def run_command(self, cmd: List[str], timeout: int = 60) -> CommandResult:
        joined = " ".join(cmd)
        if any(tok in joined for tok in self.DESTRUCTIVE_TOKENS):
            if not self.approval_cb or not self.approval_cb(f"Approve destructive command: {joined}?"):
                raise SecurityError(f"Destructive command blocked: {joined}")
        proc = subprocess.run(
            cmd,
            cwd=self.root_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return CommandResult(command=cmd, cwd=self.root_dir, returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)

    def run_tests(self, target: Optional[str] = None, runner: str = "auto") -> CommandResult:
        """Run pytest or unittest using sys.executable in self.root_dir."""
        if runner == "auto":
            has_pytest = subprocess.run(
                [sys.executable, "-m", "pytest", "--version"],
                cwd=self.root_dir,
                capture_output=True,
                text=True,
            ).returncode == 0
            runner = "pytest" if has_pytest else "unittest"

        if runner == "pytest":
            cmd = [sys.executable, "-m", "pytest", "-q"]
            if target:
                cmd.append(os.path.relpath(self.resolve_safe_path(target), self.root_dir))
        else:
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "."]
            if target:
                cmd = [sys.executable, "-m", "unittest", os.path.relpath(self.resolve_safe_path(target), self.root_dir)]
        return self.run_command(cmd, timeout=120)

    def git_status(self) -> CommandResult:
        return self.run_command(["git", "status", "--short"])

    def git_diff(self) -> CommandResult:
        return self.run_command(["git", "diff"])
