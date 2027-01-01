"""Phase 6H tests: StartupDiagnostics offline and mocked update checks."""

from startup_checks import StartupDiagnostics
from update_manager.core.update_checker import UpdateChecker


def test_startup_diagnostics_offline_and_mocked(tmp_path):
    (tmp_path / "VERSION").write_text("1.0.0\n")
    diag_off = StartupDiagnostics(str(tmp_path), offline=True).run()
    assert any(d.name == "Update check" and "offline" in d.detail for d in diag_off)

    checker = UpdateChecker(str(tmp_path), fetcher=lambda _: {"tag_name": "v1.1.0", "body": ""})
    diag_on = StartupDiagnostics(str(tmp_path), offline=False, update_checker=checker).run()
    assert any(d.name == "Update check" and d.detail == "update_available" for d in diag_on)
