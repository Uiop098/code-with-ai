# Phase 6I — Initial Audit

- **Repository:** `Uiop098/code-with-ai` (`master` @ `47a3d72`, clean working tree)
- **Root Cause of Previous `/update` Limitation:** `CommandRegistry._cmd_update` only called `UpdateChecker.check()` and ignored subcommands (`check`, `status`, `notes`, `now`, `skip`, `help`). Additionally, no `.github/workflows/release.yml` or standalone `scripts/update.sh` existed.
- **Repair Plan:** Add `.github/workflows/release.yml`, `scripts/update.sh`, full `/update` subcommands in `CommandRegistry`, and `docs/RELEASING.md`.
