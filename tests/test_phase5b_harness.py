"""Phase 5B tests: AgentRegistry, MemoryManager, constrained action protocol, and HarnessExecutionLoop."""

import json
from agent_memory.core.memory_manager import MemoryManager
from agent_providers import ProviderConfig, ProviderManager, parse_constrained_action
from agents.core.agent_registry import AgentRegistry
from agents.core.execution_loop import HarnessExecutionLoop


class ScriptedHarnessProvider(ProviderManager):
    def __init__(self, responses):
        super().__init__([ProviderConfig(name="scripted", base_url="http://localhost", model="small-local")])
        self._responses = list(responses)

    def chat(self, messages, stream=False, on_token=None):
        return self._responses.pop(0)


def test_agent_registry_roles_and_skills():
    reg = AgentRegistry()
    assert "coder" in reg.list_roles()
    assert "bug_fixing" in reg.list_skills()
    assert reg.get_role("planner") is not None


def test_memory_persistence_dedup_isolation_and_secrets(tmp_path):
    p1 = tmp_path / "proj1"
    p2 = tmp_path / "proj2"
    p1.mkdir()
    p2.mkdir()
    db = str(tmp_path / "shared.db")

    m1 = MemoryManager(str(p1), db_path=db)
    m2 = MemoryManager(str(p2), db_path=db)
    assert m1.remember("semantic", "Use pytest with key sk-1234567890abcdef123456", verified=True) is True
    assert m1.remember("semantic", "Use pytest with key sk-1234567890abcdef123456", verified=True) is False  # dedup

    hits1 = m1.retrieve("pytest")
    assert len(hits1) == 1
    assert "[REDACTED]" in hits1[0].content
    assert m2.retrieve("pytest") == []  # project isolation
    exported = m1.export_json()
    assert len(exported) == 1 and exported[0]["category"] == "semantic"
    m1.remember("working", "temp note", verified=False)
    assert m1.prune_older_than(0.0) >= 1


def test_constrained_action_parser():
    assert parse_constrained_action("not json") is None
    parsed = parse_constrained_action('Sure: {"action": "read_file", "arguments": {"path": "a.py"}}')
    assert parsed is not None and parsed["action"] == "read_file"


def test_harness_execution_loop_and_security(tmp_path):
    responses = [
        "malformed output",
        json.dumps({"action": "write_file", "arguments": {"path": "app.py", "content": "def f():\n    return 1\n"}}),
        json.dumps({"action": "write_file", "arguments": {"path": "test_app.py", "content": "from app import f\n\ndef test_f():\n    assert f() == 1\n"}}),
        json.dumps({"action": "finish", "arguments": {}}),
    ]
    loop = HarnessExecutionLoop(str(tmp_path), ScriptedHarnessProvider(responses))
    ok, task, report = loop.run("t1", "Create app and test")
    assert ok is True
    assert task.status == "completed"
    assert report.completed is True

    # Security: block path traversal proposed by model
    bad_loop = HarnessExecutionLoop(
        str(tmp_path),
        ScriptedHarnessProvider([json.dumps({"action": "write_file", "arguments": {"path": "../evil.py", "content": "x"}})]),
    )
    ok2, task2, report2 = bad_loop.run("t2", "Unsafe write")
    assert ok2 is False
    assert task2.status == "failed"
    assert "Security blocked" in report2.reason
