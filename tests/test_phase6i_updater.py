"""Phase 6I tests: /update subcommands, scripts/update.sh, and release.yml workflow."""

import os
import subprocess
from command_system.core.command_registry import CommandRegistry
from update_manager.core.update_checker import UpdateChecker


def test_update_command_subcommands(tmp_path):
    (tmp_path / "VERSION").write_text("1.0.0\n")
    reg = CommandRegistry(str(tmp_path))
    reg.updates = UpdateChecker(
        str(tmp_path),
        fetcher=lambda _: {"tag_name": "v1.2.0", "body": "- New release"},
    )
    assert "Usage: /update" in reg.execute("/update help")
    assert "update_available" in reg.execute("/update check")
    assert "New release" in reg.execute("/update notes")
    assert "Skipped version v1.2.0" in reg.execute("/update skip")


def test_update_script_and_release_workflow():
    root = os.path.dirname(os.path.dirname(__file__))
    script = os.path.join(root, "scripts", "update.sh")
    assert os.access(script, os.X_OK)
    out = subprocess.run([script, "--version"], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "1.0.0"

    wf = os.path.join(root, ".github", "workflows", "release.yml")
    assert os.path.exists(wf)
    assert "action-gh-release" in open(wf, encoding="utf-8").read()
