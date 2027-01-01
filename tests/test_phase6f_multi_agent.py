"""Phase 6F tests: multi-agent messaging, context isolation, parallel execution, and conflict detection."""

import pytest

from agents.core.multi_agent import AgentMessage, MessageBus, MultiAgentCoordinator, Subtask


def test_message_bus_validation_and_isolation():
    bus = MessageBus()
    with pytest.raises(ValueError):
        bus.send(AgentMessage(sender="", recipient="coder", task_id="t1", msg_type="task", payload={}))
    bus.send(AgentMessage(sender="planner", recipient="coder", task_id="t1", msg_type="task", payload={"x": 1}))
    assert len(bus.for_task("t1")) == 1
    assert bus.for_task("t2") == []


def test_parallel_execution_and_conflict_detection():
    coord = MultiAgentCoordinator(max_workers=2)
    assert coord.verify_independent_review("coder", "reviewer") is True
    assert coord.verify_independent_review("coder", "coder") is False

    # Parallel non-conflicting subtasks
    res = coord.run_parallel(
        "t_ok",
        [
            Subtask(id="s1", role="coder", target_files=["a.py"], handler=lambda _: "a_ok"),
            Subtask(id="s2", role="tester", target_files=["b.py"], handler=lambda _: "b_ok"),
        ],
    )
    assert res["status"] == "completed"
    assert res["completed"] == ["s1", "s2"]

    # Conflicting target files in same ready batch
    res_conf = coord.run_parallel(
        "t_conf",
        [
            Subtask(id="c1", role="coder", target_files=["shared.py"], handler=lambda _: "1"),
            Subtask(id="c2", role="coder", target_files=["shared.py"], handler=lambda _: "2"),
        ],
    )
    assert res_conf["status"] == "conflict"
