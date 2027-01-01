"""Phase 6E tests: RequirementAnalyzer, DependencyInspector, SelfCorrectionEngine, and DeliveryReport."""

from agents.core.development_manager import (
    AutonomousDevelopmentManager,
    DependencyInspector,
    RequirementAnalyzer,
)
from permission_manager.core.permission_registry import PermissionManager


def test_requirement_analysis_and_dependency_inspection(tmp_path):
    ra = RequirementAnalyzer()
    assert ra.analyze("fix").ambiguous is True
    res = ra.analyze("Add multiply function. Add unit tests.")
    assert res.ambiguous is False
    assert len(res.requirements) == 2

    (tmp_path / "requirements.txt").write_text("pytest>=8.0\n")
    deps = DependencyInspector().inspect(str(tmp_path))
    assert "pytest>=8.0" in deps["python"]


def test_autonomous_development_self_correction_and_delivery(tmp_path):
    mgr = AutonomousDevelopmentManager(str(tmp_path), max_correction_attempts=3)
    proposed = {
        "calc.py": "def mul(a, b):\n    return a + b\n",  # deliberate bug
        "test_calc.py": "from calc import mul\n\ndef test_mul():\n    assert mul(3, 4) == 12\n",
    }
    report = mgr.execute(
        "Implement mul and tests",
        proposed,
        fix_cb=lambda attempt, cause: {"calc.py": "def mul(a, b):\n    return a * b\n"},
    )
    assert report.success is True
    assert report.attempts == 1
    assert report.review_approved is True
    assert "calc.py" in report.files_modified


def test_autonomous_development_permission_and_retry_cap(tmp_path):
    pm = PermissionManager(approval_cb=lambda _: False)
    mgr = AutonomousDevelopmentManager(str(tmp_path), permissions=pm, max_correction_attempts=2)
    rep_denied = mgr.execute("Add feature X", {"x.py": "X = 1\n"})
    assert rep_denied.success is False and "Permission denied" in rep_denied.notes
