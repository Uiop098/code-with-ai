# Phase 6G — Universal AI Model Management & NVIDIA Nemotron

- **Configuration:** `config/models.json` (and `config/models.example.json`) managed by `ModelConfigManager` (`agent_model_config.py`).
- **Custom & Local Endpoints:** Supports `localhost`, `127.0.0.1`, custom LAN IPs, and custom ports without modifying Python source code.
- **NVIDIA Nemotron:** Built-in preset (`https://integrate.api.nvidia.com/v1`, `auth.secret_ref: "NVIDIA_API_KEY"`, `enabled: false`). Raw API keys are never stored in `models.json` and are masked via `mask_secret()`.
- **Multi-Agent Routing & Consensus:** `MultiAgentCoordinator.assign_model_for_role()` and `consensus()` in `agents/core/multi_agent.py`.
