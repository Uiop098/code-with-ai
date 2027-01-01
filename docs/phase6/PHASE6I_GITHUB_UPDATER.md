# Phase 6I — GitHub Version Management & One-Click Self-Updater

- **Authoritative Version:** `VERSION` (`1.0.0`) + GitHub Releases API (`Uiop098/code-with-ai`).
- **Release Workflow:** `.github/workflows/release.yml` validates `VERSION == tag`, builds `code-with-ai-v<tag>.tar.gz` + `checksums.txt`, and publishes the GitHub Release.
- **Standalone Updater:** `scripts/update.sh` (`--check`, `--yes`, `--version`, `--help`).
- **In-App Commands:** `/update [check|status|notes|now|skip|help]` in `command_system/core/command_registry.py`.
