"""Universal model configuration manager supporting custom endpoints, local IPs/ports, and NVIDIA Nemotron."""

from __future__ import annotations

import json
import os
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agent_providers import ProviderConfig, ProviderManager


def mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}...{secret[-4:]}"


def validate_model_entry(entry: Dict[str, Any]) -> None:
    for req in ("id", "name", "provider", "model", "base_url"):
        if not entry.get(req):
            raise ValueError(f"Missing required model field: {req}")
    parsed = urllib.parse.urlparse(entry["base_url"])
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid base_url: {entry['base_url']}")
    auth = entry.get("auth", {})
    if "api_key" in auth and auth["api_key"]:
        raise ValueError("Do not store raw api_key in models.json; use auth.secret_ref")


class ModelConfigManager:
    """Loads, validates, and converts config/models.json entries into ProviderConfig."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.config_path = os.path.join(self.root_dir, "config", "models.json")
        self.models: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.config_path):
            self.models = []
            return self.models
        with open(self.config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data.get("models", [])
        for e in entries:
            validate_model_entry(e)
        self.models = entries
        return self.models

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        for e in self.models:
            validate_model_entry(e)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump({"models": self.models}, f, indent=2)

    def add_model(self, entry: Dict[str, Any]) -> None:
        validate_model_entry(entry)
        self.models = [m for m in self.models if m["id"] != entry["id"]]
        self.models.append(entry)
        self.save()

    def get_model(self, model_id: str) -> Optional[Dict[str, Any]]:
        return next((m for m in self.models if m["id"] == model_id), None)

    def to_provider_config(self, model_id: str) -> ProviderConfig:
        entry = self.get_model(model_id)
        if not entry:
            raise KeyError(f"Unknown model id: {model_id}")
        auth = entry.get("auth", {})
        secret_ref = auth.get("secret_ref", "")
        api_key = os.environ.get(secret_ref, "").strip() if secret_ref else ""
        if auth.get("type") == "bearer" and not api_key:
            raise ValueError(f"Missing API key environment variable: {secret_ref}")
        ptype = "ollama" if entry.get("provider") == "ollama" else "openai"
        return ProviderConfig(
            name=entry["id"],
            base_url=entry["base_url"],
            api_key=api_key,
            model=entry["model"],
            provider_type=ptype,
            timeout=int(entry.get("timeout", 120)),
        )

    def get_reasoning_config(self, model_id: str) -> Dict[str, Any]:
        entry = self.get_model(model_id) or {}
        defaults = {
            "enabled": False,
            "default_effort": "medium",
            "supported_efforts": ["low", "medium", "high", "extra_high"],
        }
        return {**defaults, **entry.get("reasoning", {})}

    def get_context_config(self, model_id: str) -> Dict[str, Any]:
        entry = self.get_model(model_id) or {}
        defaults = {
            "window_size": 32768,
            "max_output_tokens": 4096,
            "reserved_tokens": 2048,
            "warning_threshold": 0.80,
            "metadata_source": "default",
        }
        return {**defaults, **entry.get("context", {})}
