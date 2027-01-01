# Phase 6H — Interactive CLI/TUI, Slash Command Intelligence & Session Management

- **Command Registry (`command_system/core/command_registry.py`):** `CommandMeta` metadata, inert `suggest(prefix)` autocomplete, `/help <cmd>`, `/effort`, `/context`, `/session`.
- **Session Persistence (`session_manager.py`, `cwai_session.py`):** Atomic JSON writes (`0o600`), no raw credentials, `cwai-session` CLI (`list`, `latest`, `info`, `resume`, `delete --yes`).
- **Startup Diagnostics (`startup_checks.py`):** Offline-safe version, runtime, model registry, session storage, and update checks.
- **Model Controls (`agent_model_config.py`):** Per-model `reasoning` effort and `context` window defaults.
