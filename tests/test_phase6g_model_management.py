"""Phase 6G tests: ModelConfigManager, custom IP/port, NVIDIA Nemotron preset, and secret masking."""

import pytest

from agent_model_config import ModelConfigManager, mask_secret, validate_model_entry


def test_model_config_load_and_custom_lan_endpoint(tmp_path):
    mgr = ModelConfigManager(str(tmp_path))
    mgr.add_model({
        "id": "lan-qwen",
        "name": "LAN Qwen",
        "provider": "custom",
        "model": "qwen2.5-coder",
        "base_url": "http://192.168.1.100:1234/v1",
        "auth": {"type": "none"},
        "enabled": True,
    })
    mgr2 = ModelConfigManager(str(tmp_path))
    pc = mgr2.to_provider_config("lan-qwen")
    assert pc.base_url == "http://192.168.1.100:1234/v1"
    assert pc.model == "qwen2.5-coder"


def test_nvidia_preset_missing_key_and_secret_masking(tmp_path, monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    mgr = ModelConfigManager(str(tmp_path))
    mgr.add_model({
        "id": "nvidia-nemotron",
        "name": "NVIDIA Nemotron",
        "provider": "nvidia",
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "auth": {"type": "bearer", "secret_ref": "NVIDIA_API_KEY"},
        "enabled": False,
    })
    with pytest.raises(ValueError, match="NVIDIA_API_KEY"):
        mgr.to_provider_config("nvidia-nemotron")

    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-1234567890abcdef")
    pc = mgr.to_provider_config("nvidia-nemotron")
    assert pc.api_key == "nvapi-1234567890abcdef"
    assert mask_secret(pc.api_key) == "nvap...cdef"

    with pytest.raises(ValueError):
        validate_model_entry({
            "id": "bad",
            "name": "Bad",
            "provider": "custom",
            "model": "m",
            "base_url": "http://127.0.0.1:8080/v1",
            "auth": {"type": "bearer", "api_key": "raw-secret-not-allowed"},
        })
