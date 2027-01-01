"""Tests for ProjectIndex, symbol search, dependency graph, and secret redaction."""

from agent_index import ProjectIndex, redact_secrets


def test_secret_redaction():
    text = "token=sk-1234567890abcdef123456"
    assert "[REDACTED]" in redact_secrets(text)
    assert "sk-1234567890abcdef123456" not in redact_secrets(text)


def test_index_and_symbols(tmp_path):
    (tmp_path / "mod_a.py").write_text("def hello():\n    return 1\n")
    (tmp_path / "mod_b.py").write_text("import mod_a\n\nclass Runner:\n    pass\n")
    idx = ProjectIndex(str(tmp_path))
    diff = idx.update()
    assert "mod_a.py" in diff["added"]
    assert "mod_b.py" in diff["added"]
    assert any(s["name"] == "hello" for s in idx.search_symbols("hello"))
    assert "mod_a.py" in idx.data["dependencies"]["mod_b.py"]
