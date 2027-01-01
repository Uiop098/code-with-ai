"""Phase 6C tests: ToolOrchestrator, AgentOrchestrator, dependency ordering, and recovery."""

from agents.core.agent_orchestrator import AgentOrchestrator, TaskNode
from agents.core.tool_orchestrator import ToolOrchestrator, ToolSpec
from permission_manager.core.permission_registry import PermissionManager


def test_tool_orchestrator_discovery_validation_and_permissions():
    pm = PermissionManager(approval_cb=lambda _: False)
    orch = ToolOrchestrator(permissions=pm)
    orch.register(ToolSpec("read_src", "Read source file", ["path"], "read_files", lambda a: f"read:{a['path']}"))
    orch.register(ToolSpec("del_src", "Delete source file", ["path"], "delete_files", lambda a: "deleted"))

    assert "read_src" in orch.select_for_task("read source")
    assert orch.execute("unknown", {}).success is False
    assert orch.execute("read_src", {}).success is False  # missing arg
    assert orch.execute("read_src", {"path": "a.py"}).success is True
    assert orch.execute("del_src", {"path": "a.py"}).success is False  # permission denied


def test_agent_orchestrator_dependencies_retries_and_resume():
    order = []
    orch = ToolOrchestrator()
    orch.register(ToolSpec("step_a", "First step", [], "read_files", lambda _: order.append("a") or "ok"))
    orch.register(ToolSpec("step_b", "Second step", [], "read_files", lambda _: order.append("b") or "ok"))

    agent = AgentOrchestrator(orch, max_retries=1)
    nodes = [
        TaskNode(id="n2", tool="step_b", depends_on=["n1"]),
        TaskNode(id="n1", tool="step_a"),
    ]
    res = agent.run_plan(nodes)
    assert res["status"] == "completed"
    assert order == ["a", "b"]

    # Resume skipping n1
    order.clear()
    res2 = agent.run_plan(nodes, completed_ids={"n1"})
    assert res2["status"] == "completed"
    assert order == ["b"]
