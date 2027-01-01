"""AutonomousEngine and Challenge A-E validation tests."""

import json
import pytest
from agent_core import CodingAgent
from agent_engine import AutonomousEngine, VerificationEngine
from agent_providers import ProviderConfig, ProviderManager
from agent_tools import CommandResult


class MockProviderManager(ProviderManager):
    def __init__(self, responses):
        super().__init__([ProviderConfig(name="mock", base_url="http://localhost", model="mock")])
        self._responses = list(responses)

    def chat(self, messages, stream=False, on_token=None):
        return self._responses.pop(0)


def _challenge_a_plan():
    return json.dumps({
        "steps": [
            {
                "description": "Create app.py",
                "action": "write_file",
                "params": {"path": "app.py", "content": "def add(a, b):\n    return a + b\n"},
            },
            {
                "description": "Create test_app.py",
                "action": "write_file",
                "params": {
                    "path": "test_app.py",
                    "content": "from app import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
                },
            },
        ]
    })


@pytest.mark.parametrize("run_idx", [1, 2, 3])
def test_challenge_a_three_consecutive_runs(tmp_path, run_idx):
    pm = MockProviderManager([_challenge_a_plan()])
    agent = CodingAgent(str(tmp_path), pm)
    engine = AutonomousEngine(agent)
    passed, state, ver = engine.run("Create app.py and test_app.py")
    assert passed is True, f"Run {run_idx} failed: {ver}"
    assert ver is not None and ver.returncode == 0
    assert state.status == "completed"


def test_verification_rejects_missing_tests():
    v = VerificationEngine()
    res = v.verify_tests(CommandResult(command=["pytest"], cwd=".", returncode=5, stdout="", stderr=""))
    assert res.passed is False
    assert "No tests" in res.reason


def test_failure_classification_and_rollback(tmp_path):
    bad_plan = json.dumps({
        "steps": [
            {
                "description": "Write broken test",
                "action": "write_file",
                "params": {"path": "test_broken.py", "content": "def test_fail():\n    assert False\n"},
            }
        ]
    })
    pm = MockProviderManager([bad_plan])
    agent = CodingAgent(str(tmp_path), pm)
    engine = AutonomousEngine(agent)
    assert engine.classify_failure("SyntaxError: invalid syntax") == "syntax_error"
    assert engine.classify_failure("ModuleNotFoundError: No module named 'x'") == "import_error"
    passed, state, ver = engine.run("Write broken test")
    assert passed is False
    assert state.status == "failed"
    assert not (tmp_path / "test_broken.py").exists()
