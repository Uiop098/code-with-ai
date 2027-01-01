"""Semantic version parsing, comparison, and Git state inspection."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Tuple


SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


def parse_version(ver: str) -> Tuple[int, int, int]:
    m = SEMVER_RE.match(ver.strip())
    if not m:
        raise ValueError(f"Invalid semantic version: {ver}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def is_newer_version(candidate: str, current: str) -> bool:
    return parse_version(candidate) > parse_version(current)


@dataclass
class GitInfo:
    branch: str
    commit: str
    dirty: bool
    untracked: List[str]
    tags: List[str]


class VersionManager:
    """Manages application version, Git metadata, and release history."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.version_file = os.path.join(self.root_dir, "VERSION")

    def get_current_version(self) -> str:
        if not os.path.exists(self.version_file):
            return "0.0.0"
        with open(self.version_file, "r", encoding="utf-8") as f:
            return f.read().strip()

    def _git(self, args: List[str]) -> Optional[str]:
        try:
            proc = subprocess.run(
                ["git"] + args,
                cwd=self.root_dir,
                capture_output=True,
                text=True,
                timeout=5,
            )
            return proc.stdout.strip() if proc.returncode == 0 else None
        except Exception:
            return None

    def get_git_info(self) -> GitInfo:
        branch = self._git(["rev-parse", "--abbrev-ref", "HEAD"]) or "unknown"
        commit = self._git(["rev-parse", "--short", "HEAD"]) or "unknown"
        status_out = self._git(["status", "--porcelain"]) or ""
        lines = [l for l in status_out.splitlines() if l.strip()]
        untracked = [l[3:] for l in lines if l.startswith("?? ")]
        dirty = len(lines) > 0
        tags_out = self._git(["tag", "--sort=-v:refname"]) or ""
        tags = [t for t in tags_out.splitlines() if t.strip()]
        return GitInfo(branch=branch, commit=commit, dirty=dirty, untracked=untracked, tags=tags)
