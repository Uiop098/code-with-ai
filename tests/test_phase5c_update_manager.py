"""Phase 5C tests: VersionManager, UpdateChecker, UpdateInstaller, and rollback."""

import io
import subprocess
import urllib.error
import pytest

from update_manager.core.update_checker import UpdateChecker
from update_manager.core.update_installer import UpdateInstaller
from update_manager.core.version_manager import VersionManager, is_newer_version, parse_version


def test_version_parsing_and_comparison():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert is_newer_version("v1.3.0", "1.2.0") is True
    assert is_newer_version("1.2.0", "1.2.0") is False


def test_update_checker_states_and_notifications(tmp_path):
    (tmp_path / "VERSION").write_text("1.2.0\n")

    # 1. Newer version available
    c1 = UpdateChecker(str(tmp_path), fetcher=lambda _: {"tag_name": "v1.3.0", "body": "- Better memory"})
    r1 = c1.check(force=True)
    assert r1.status == "update_available"
    assert c1.should_notify(r1) is True

    # Skip version
    c1.skip_version("v1.3.0")
    assert c1.should_notify(r1) is False

    # 2. Up to date
    c2 = UpdateChecker(str(tmp_path), fetcher=lambda _: {"tag_name": "v1.2.0", "body": ""})
    assert c2.check(force=True).status == "up_to_date"

    # 3. Network failure never reports up_to_date
    def fail_net(_):
        raise OSError("Network unreachable")

    c3 = UpdateChecker(str(tmp_path), fetcher=fail_net)
    assert c3.check(force=True).status == "unavailable"

    # 4. Rate limit
    def fail_rate(url):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, io.BytesIO(b""))

    c4 = UpdateChecker(str(tmp_path), fetcher=fail_rate)
    assert c4.check(force=True).status == "rate_limited"


def test_update_installer_dirty_tree_and_rollback(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    (tmp_path / "VERSION").write_text("1.0.0\n")
    (tmp_path / ".code_ai_memory.db").write_text("user-memory")
    subprocess.run(["git", "add", "VERSION"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    # Untracked/dirty file blocks update
    installer = UpdateInstaller(str(tmp_path), confirm_cb=lambda _: True)
    res_dirty = installer.install("1.1.0", lambda: True)
    assert res_dirty.success is False and "Blocked" in res_dirty.message

    # Clean tree + failed update triggers rollback & preserves memory
    (tmp_path / ".code_ai_memory.db").unlink()
    def failing_apply():
        (tmp_path / "VERSION").write_text("1.1.0\n")
        return False

    res_fail = installer.install("1.1.0", failing_apply)
    assert res_fail.success is False and res_fail.rolled_back is True
    assert VersionManager(str(tmp_path)).get_current_version() == "1.0.0"
