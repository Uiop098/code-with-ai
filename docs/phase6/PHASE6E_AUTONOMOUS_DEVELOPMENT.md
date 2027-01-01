# Phase 6E — Autonomous Software Development & Self-Correction

- **`RequirementAnalyzer` (`agents/core/development_manager.py`):** Extracts structured requirements and acceptance criteria; flags ambiguous requests.
- **`DependencyInspector`:** Inspects `requirements.txt` and `package.json` without installing packages.
- **`SelfCorrectionEngine`:** Bounded correction loop (default 3, max 5 attempts) with repeated-failure detection.
- **`AutonomousDevelopmentManager`:** Coordinates `CodeReviewEngine`, `PermissionManager`, `SafeToolbox.multi_file_edit`, `SelfCorrectionEngine`, and `RegressionDetector` to produce a `DeliveryReport`.
