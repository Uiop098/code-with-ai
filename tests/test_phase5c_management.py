"""Phase 5C tests: permissions, rules engine, memory edit/rewrite/backup, and commands."""

import pytest

from agent_memory.core.memory_manager import MemoryManager
from command_system.core.command_registry import CommandRegistry
from command_system.core.custom_command_manager import CustomCommand
from permission_manager.core.permission_registry import PermissionManager
from rules_engine.core.rule_engine import Rule, RuleEngine


def test_permission_manager_least_privilege_and_revocation():
    pm = PermissionManager(approval_cb=lambda _: False)
    assert pm.check("read_files") is True
    assert pm.check("delete_files") is False
    pm.grant("modify_files", "project", actor="user")
    assert pm.check("modify_files") is True
    pm.revoke("modify_files", actor="user")
    assert pm.check("modify_files") is False
    with pytest.raises(PermissionError):
        pm.grant("delete_files", "always", actor="llm")
    assert len(pm.audit_log) >= 4


def test_rules_engine_precedence_and_security_protection():
    re_eng = RuleEngine()
    re_eng.add_rule(Rule(name="prefer_pytest", scope="project", description="Use pytest", priority=70))
    active = re_eng.active_rules()
    assert active[0].name == "no_path_escape"
    with pytest.raises(PermissionError):
        re_eng.set_enabled("no_path_escape", False)
    with pytest.raises(PermissionError):
        re_eng.add_rule(Rule(name="no_path_escape", scope="project", description="Override"))


def test_memory_edit_rewrite_preview_and_backup(tmp_path):
    mm = MemoryManager(str(tmp_path))
    mm.remember("project", "Original architecture note", verified=True)
    rec = mm.retrieve("architecture")[0]

    preview = mm.preview_rewrite(rec.id, "Short technical summary")
    assert "-Original architecture note" in preview
    assert "+Short technical summary" in preview

    diff = mm.edit_record(rec.id, "Short technical summary")
    assert "+Short technical summary" in diff

    bpath = str(tmp_path / "backups" / "mem.db.bak")
    mm.backup_sqlite(bpath)
    mm.clear()
    assert mm.export_json() == []
    mm.restore_sqlite(bpath)
    assert len(mm.export_json()) == 1


def test_command_registry_and_custom_commands(tmp_path):
    (tmp_path / "VERSION").write_text("1.0.0\n")
    reg = CommandRegistry(str(tmp_path))
    assert "Available commands:" in reg.execute("/help")
    assert "v1.0.0" in reg.execute("/version")
    assert "coder" in reg.execute("/agents")
    assert "no_path_escape" in reg.execute("/rules")
    assert "Granted modify_files=project" in reg.execute("/permissions grant modify_files project")
    assert "Unknown command" in reg.execute("/nonexistent")

    reg.custom.create(CustomCommand(name="review-security", description="Audit security", instructions="Check paths"))
    assert "Custom command 'review-security'" in reg.execute("/review-security")
