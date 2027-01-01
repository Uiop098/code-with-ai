# Update Manager (`update_manager/`)

- **Version Identity:** Reads semantic version from `VERSION` (`MAJOR.MINOR.PATCH`) and Git branch/commit/tag state.
- **Update Detection:** Checks `Uiop098/code-with-ai` releases/tags via GitHub API with local caching. Network errors or rate limits return `status="unavailable"` (never `"up_to_date"`).
- **Notifications:** Supports `Update Now`, `View Changes`, `Remind Me Later`, and `Skip This Version` without repeating dismissed alerts.
- **Safe Installation & Rollback:** Blocks on dirty working trees unless confirmed, preserves `.code_ai_memory.db` and user configs, creates a backup before applying, and rolls back without `git reset --hard`.
