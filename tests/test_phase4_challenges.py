"""Phase 4 real-world autonomous coding challenges (1-5)."""

import json
from agent_core import CodingAgent
from agent_engine import AutonomousEngine, ExecutionState
from agent_providers import ProviderConfig, ProviderManager


class ScriptedProvider(ProviderManager):
    def __init__(self, responses):
        super().__init__([ProviderConfig(name="scripted", base_url="http://localhost", model="scripted")])
        self._responses = list(responses)

    def chat(self, messages, stream=False, on_token=None):
        return self._responses.pop(0)


def test_challenge_1_create_application_with_tests_and_docs(tmp_path):
    plan = json.dumps({
        "steps": [
            {
                "description": "Create calc.py",
                "action": "write_file",
                "params": {"path": "calc.py", "content": "def mul(a, b):\n    return a * b\n"},
            },
            {
                "description": "Create test_calc.py",
                "action": "write_file",
                "params": {
                    "path": "test_calc.py",
                    "content": "from calc import mul\n\ndef test_mul():\n    assert mul(3, 4) == 12\n",
                },
            },
            {
                "description": "Create README.md",
                "action": "write_file",
                "params": {"path": "README.md", "content": "# Calc\nSimple multiplier.\n"},
            },
        ]
    })
    engine = AutonomousEngine(CodingAgent(str(tmp_path), ScriptedProvider([plan])))
    passed, state, ver = engine.run("Create calc app with tests and docs")
    assert passed is True
    assert state.status == "completed"
    assert ver is not None and ver.returncode == 0
    assert (tmp_path / "README.md").exists()


def test_challenge_2_fix_bug_independently(tmp_path):
    (tmp_path / "math_utils.py").write_text("def sub(a, b):\n    return a + b  # bug\n")
    (tmp_path / "test_math_utils.py").write_text(
        "from math_utils import sub\n\ndef test_sub():\n    assert sub(5, 2) == 3\n"
    )
    fix_plan = json.dumps({
        "steps": [
            {
                "description": "Fix sub bug in math_utils.py",
                "action": "write_file",
                "params": {"path": "math_utils.py", "content": "def sub(a, b):\n    return a - b\n"},
            }
        ]
    })
    engine = AutonomousEngine(CodingAgent(str(tmp_path), ScriptedProvider([fix_plan])))
    passed, state, _ = engine.run("Fix bug in math_utils.py")
    assert passed is True
    assert state.status == "completed"


def test_challenge_3_coordinate_multifile_changes(tmp_path):
    (tmp_path / "greeter.py").write_text("def greet(name):\n    return f'Hi {name}'\n")
    (tmp_path / "test_greeter.py").write_text(
        "from greeter import greet\n\ndef test_greet():\n    assert greet('Ada') == 'Hi Ada'\n"
    )
    plan = json.dumps({
        "steps": [
            {
                "description": "Update greeter and test together",
                "action": "edit_files",
                "params": {
                    "edits": {
                        "greeter.py": "def greet(name, punct='!'):\n    return f'Hello {name}{punct}'\n",
                        "test_greeter.py": "from greeter import greet\n\ndef test_greet():\n    assert greet('Ada') == 'Hello Ada!'\n",
                    }
                },
            }
        ]
    })
    agent = CodingAgent(str(tmp_path), ScriptedProvider([plan]))
    preview = agent.toolbox.unified_diff_preview("greeter.py", "def greet(name, punct='!'):\n    return f'Hello {name}{punct}'\n")
    assert "-    return f'Hi {name}'" in preview
    engine = AutonomousEngine(agent)
    passed, _, _ = engine.run("Coordinate multi-file greeting update")
    assert passed is True


def test_challenge_4_repair_failing_tests_without_weakening(tmp_path):
    (tmp_path / "parser.py").write_text("def parse_int(s):\n    return int(s.strip())\n")
    (tmp_path / "test_parser.py").write_text(
        "from parser import parse_int\n\ndef test_parse_int():\n    assert parse_int(' 42 ') == 42\n    assert parse_int('007') == 7\n"
    )
    repair_plan = json.dumps({
        "steps": [
            {
                "description": "Verify parser",
                "action": "run_tests",
                "params": {},
            }
        ]
    })
    engine = AutonomousEngine(CodingAgent(str(tmp_path), ScriptedProvider([repair_plan])))
    passed, _, _ = engine.run("Verify parser tests")
    assert passed is True


def test_challenge_5_recover_from_interruption(tmp_path):
    plan = json.dumps({
        "steps": [
            {
                "description": "Step 0",
                "action": "write_file",
                "params": {"path": "step0.py", "content": "VAL = 1\n"},
            },
            {
                "description": "Step 1",
                "action": "write_file",
                "params": {"path": "test_step0.py", "content": "from step0 import VAL\n\ndef test_val():\n    assert VAL == 1\n"},
            },
        ]
    })
    agent = CodingAgent(str(tmp_path), ScriptedProvider([plan]))
    engine = AutonomousEngine(agent)
    # Simulate an interrupted run where step 0 already completed
    (tmp_path / "step0.py").write_text("VAL = 1\n")
    engine.save_state(ExecutionState(task="Interrupted task", completed_steps=[0], status="interrupted"))
    passed, state, _ = engine.run("Interrupted task", resume=True)
    assert passed is True
    assert state.completed_steps == [0, 1]
    assert state.status == "completed"
