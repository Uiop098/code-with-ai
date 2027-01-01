# Modular Agent Workspace (`agents/`)

Sequential, low-resource-friendly autonomous coding harness:
- `core/`: Registry, runtime, orchestrator, task manager, execution loop, completion checker.
- `profiles/`: Role capability & resource profiles (`default`, `planner`, `coder`, `reviewer`, `tester`).
- `roles/`: Role definitions (`planner`, `coder`, `reviewer`, `tester`, `debugger`).
- `skills/`: Discoverable skill contracts (`project_analysis`, `code_generation`, `bug_fixing`, `test_repair`, `security_audit`, etc.).
- `workflows/`: Standard task workflows (`create_application`, `fix_bug`, `multi_file_change`, `repair_tests`, `recover_interrupted_task`).
