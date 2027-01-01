# Phase 6D — Advanced Coding Intelligence & Autonomous Software Engineering

- **`RepoIntelligence` (`agents/core/coding_intelligence.py`):** Discovers languages, config files, test directories, and entry points while excluding `.git`, `node_modules`, `__pycache__`, and `.venv`.
- **`DebuggingEngine`:** Reproduces failures via `SafeToolbox.run_tests()`, extracts `(file, line)` locations, and classifies root causes.
- **`CodeReviewEngine`:** Blocks hardcoded secrets, destructive tokens, and Python syntax errors before changes are approved.
- **`RegressionDetector`:** Compares baseline and post-change test runs to flag regressions.
