# Phase 6F — Multi-Agent Intelligence, Collaboration & Parallel Execution

- **`MessageBus` (`agents/core/multi_agent.py`):** Validated, task-scoped agent-to-agent messaging; never grants permissions.
- **`SharedTaskContext`:** Isolated per `task_id` to prevent cross-task contamination.
- **`MultiAgentCoordinator`:** Bounded parallel execution (`ThreadPoolExecutor`, default `2`, max `4` workers, sequential fallback `max_workers=1`), file-conflict detection, and independent review enforcement (`author_role != reviewer_role`).
