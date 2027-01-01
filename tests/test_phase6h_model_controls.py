"""Phase 6H tests: per-model reasoning effort and context window defaults."""

from agent_model_config import ModelConfigManager


def test_reasoning_and_context_defaults(tmp_path):
    mcm = ModelConfigManager(str(tmp_path))
    mcm.add_model({
        "id": "m1",
        "name": "M1",
        "provider": "custom",
        "model": "m1",
        "base_url": "http://127.0.0.1:8080/v1",
        "reasoning": {"enabled": True, "default_effort": "high"},
        "context": {"window_size": 16384, "max_output_tokens": 2048},
    })
    assert mcm.get_reasoning_config("m1")["default_effort"] == "high"
    assert mcm.get_context_config("m1")["window_size"] == 16384
