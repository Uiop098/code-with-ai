# Phase 6C — Autonomous Agent Intelligence & Tool Orchestration

- **`ToolOrchestrator` (`agents/core/tool_orchestrator.py`):** Dynamic tool registration, keyword-based tool selection, required-argument validation, `PermissionManager` enforcement, and `ToolCallRecord` history.
- **`AgentOrchestrator` (`agents/core/agent_orchestrator.py`):** Dependency-ordered `TaskNode` execution, cycle detection, bounded retries (`max_retries`), phase tracking (`planning` -> `executing` -> `recovering` -> `completed`/`failed`), and resume support via `completed_ids`.
- **Testing:** Deterministic mock/unit tests in `tests/test_phase6c_autonomous.py`. Live LLM inference remains unverified in this runtime.
