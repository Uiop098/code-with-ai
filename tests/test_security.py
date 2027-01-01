"""Security and checkpoint tests for SafeToolbox and CheckpointManager."""

import os
import pytest
from agent_tools import SafeToolbox, SecurityError


def test_path_traversal_blocked(tmp_path):
    tb = SafeToolbox(str(tmp_path))
    with pytest.raises(SecurityError):
        tb.read_file("../outside.txt")
    with pytest.raises(SecurityError):
        tb.write_file("/etc/passwd", "nope")


def test_sibling_prefix_blocked(tmp_path):
    ws = tmp_path / "proj"
    ws.mkdir()
    sibling = tmp_path / "proj_other"
    sibling.mkdir()
    (sibling / "secret.txt").write_text("secret")
    tb = SafeToolbox(str(ws))
    with pytest.raises(SecurityError):
        tb.read_file(str(sibling / "secret.txt"))


def test_multifile_checkpoint_and_rollback(tmp_path):
    tb = SafeToolbox(str(tmp_path))
    tb.write_file("a.py", "v1\n")
    cid, _ = tb.multi_file_edit({"a.py": "v2\n", "b.py": "new\n"})
    assert tb.read_file("a.py") == "v2\n"
    assert (tmp_path / "b.py").exists()
    tb.checkpoints.rollback(cid)
    assert tb.read_file("a.py") == "v1\n"
    assert not (tmp_path / "b.py").exists()
