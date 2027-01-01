"""Phase 6D tests: RepoIntelligence, DebuggingEngine, CodeReviewEngine, and RegressionDetector."""

from agent_tools import SafeToolbox
from agents.core.coding_intelligence import (
    CodeReviewEngine,
    DebuggingEngine,
    RegressionDetector,
    RepoIntelligence,
)


def test_repo_intelligence_discovery(tmp_path):
    (tmp_path / "app.py").write_text("def main():\n    return 1\n")
    (tmp_path / "requirements.txt").write_text("pytest\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n")

    overview = RepoIntelligence(str(tmp_path)).analyze()
    assert overview.languages.get(".py", 0) >= 2
    assert "requirements.txt" in overview.configs
    assert "tests" in overview.test_dirs
    assert "app.py" in overview.entry_points


def test_debugging_and_regression_detection(tmp_path):
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (tmp_path / "test_calc.py").write_text("from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")

    tb = SafeToolbox(str(tmp_path))
    diag = DebuggingEngine(tb).diagnose()
    assert diag.reproduced is True
    assert diag.root_cause == "assertion_failure"

    reg = RegressionDetector(tb).check(baseline_passed=True)
    assert reg["regressed"] is True


def test_code_review_engine_blocks_secrets_and_syntax_errors():
    rev = CodeReviewEngine()
    bad = rev.review_changes({
        "a.py": "KEY = 'sk-1234567890abcdef123456'\n",
        "b.py": "def broken(:\n",
    })
    assert bad.approved is False
    assert len(bad.issues) >= 2

    good = rev.review_changes({"ok.py": "def add(a, b):\n    return a + b\n"})
    assert good.approved is True
