"""GitHub release/tag update checker with caching, rate-limit handling, and dismissal state."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Callable, Optional

from update_manager.core.version_manager import VersionManager, is_newer_version


@dataclass
class UpdateCheckResult:
    status: str  # update_available | up_to_date | unavailable | rate_limited
    current_version: str
    latest_version: Optional[str] = None
    release_notes: str = ""
    checked_at: float = 0.0
    error: str = ""


class UpdateChecker:
    """Checks Uiop098/code-with-ai for newer releases with local caching."""

    REPO = "Uiop098/code-with-ai"

    def __init__(
        self,
        root_dir: str,
        cache_ttl_seconds: int = 3600,
        fetcher: Optional[Callable[[str], dict]] = None,
    ):
        self.root_dir = os.path.realpath(root_dir)
        self.vm = VersionManager(self.root_dir)
        self.cache_ttl = cache_ttl_seconds
        self.fetcher = fetcher or self._default_fetch
        self.state_path = os.path.join(self.root_dir, ".code_ai_update_state.json")

    def _default_fetch(self, url: str) -> dict:
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "code-with-ai"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _load_state(self) -> dict:
        if not os.path.exists(self.state_path):
            return {"skipped_versions": [], "dismissed_until": 0.0, "cache": None}
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"skipped_versions": [], "dismissed_until": 0.0, "cache": None}

    def _save_state(self, state: dict) -> None:
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

    def skip_version(self, version: str) -> None:
        st = self._load_state()
        if version not in st.setdefault("skipped_versions", []):
            st["skipped_versions"].append(version)
        self._save_state(st)

    def remind_later(self, seconds: int = 86400) -> None:
        st = self._load_state()
        st["dismissed_until"] = time.time() + seconds
        self._save_state(st)

    def should_notify(self, result: UpdateCheckResult) -> bool:
        if result.status != "update_available" or not result.latest_version:
            return False
        st = self._load_state()
        if result.latest_version in st.get("skipped_versions", []):
            return False
        if time.time() < st.get("dismissed_until", 0.0):
            return False
        return True

    def check(self, force: bool = False) -> UpdateCheckResult:
        current = self.vm.get_current_version()
        st = self._load_state()
        cached = st.get("cache")
        if not force and cached and (time.time() - cached.get("checked_at", 0.0)) < self.cache_ttl:
            return UpdateCheckResult(**cached)

        url = f"https://api.github.com/repos/{self.REPO}/releases/latest"
        try:
            data = self.fetcher(url)
            latest = data.get("tag_name", "").strip()
            notes = data.get("body", "")
            status = "update_available" if latest and is_newer_version(latest, current) else "up_to_date"
            res = UpdateCheckResult(
                status=status,
                current_version=current,
                latest_version=latest or current,
                release_notes=notes,
                checked_at=time.time(),
            )
            st["cache"] = asdict(res)
            self._save_state(st)
            return res
        except urllib.error.HTTPError as exc:
            status = "rate_limited" if exc.code in (403, 429) else "unavailable"
            return UpdateCheckResult(status=status, current_version=current, checked_at=time.time(), error=str(exc))
        except Exception as exc:
            return UpdateCheckResult(status="unavailable", current_version=current, checked_at=time.time(), error=str(exc))
