"""Phase 6H tests: CommandRegistry metadata, autocomplete, /effort, /context."""

from command_system.core.command_registry import CommandRegistry


def test_command_suggest_and_help(tmp_path):
    reg = CommandRegistry(str(tmp_path))
    s_eff = reg.suggest("/eff")
    assert len(s_eff) == 1 and s_eff[0].name == "/effort"
    assert "Usage:" in reg.execute("/help effort")
    assert "Reasoning effort set to: high" in reg.execute("/effort high")
    assert "Invalid effort" in reg.execute("/effort bogus")
    assert "Context window set to: 65536" in reg.execute("/context set 65536")
