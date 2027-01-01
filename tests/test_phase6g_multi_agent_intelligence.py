"""Phase 6G tests: role-based model assignment and multi-agent consensus."""

from agents.core.multi_agent import MultiAgentCoordinator


def test_role_based_model_assignment_and_consensus():
    coord = MultiAgentCoordinator(max_workers=2)
    coord.assign_model_for_role("planner", "nvidia-nemotron")
    coord.assign_model_for_role("coder", "local-llamacpp")
    assert coord.get_model_for_role("planner") == "nvidia-nemotron"
    assert coord.get_model_for_role("coder") == "local-llamacpp"
    assert coord.get_model_for_role("tester", default="local-llamacpp") == "local-llamacpp"

    c_agree = coord.consensus({"coder": "use pytest", "reviewer": "use pytest"})
    assert c_agree["agreed"] is True

    c_disagree = coord.consensus({"coder": "patch A", "reviewer": "patch B"})
    assert c_disagree["agreed"] is False
    assert len(c_disagree["disagreements"]) == 2
