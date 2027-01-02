"""Provider management for Code With AI agent: OpenAI-compatible, Ollama, llama.cpp."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional


@dataclass
class ModelCapabilities:
    model: str
    context_window: int = 8192
    max_output_tokens: int = 2048
    native_tool_calling: bool = False
    json_reliability: str = "medium"  # low | medium | high
    streaming_support: bool = True


def parse_constrained_action(raw_text: str) -> Optional[Dict[str, Any]]:
    """Extract and validate a constrained JSON action from a text-only model response."""
    if not isinstance(raw_text, str) or not raw_text:
        return None
    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(raw_text[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "action" not in data:
        return None
    if not isinstance(data.get("arguments", {}), dict):
        return None
    return data


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    api_key: str = ""
    model: str = ""
    provider_type: str = "openai"  # openai | ollama | llamacpp
    timeout: int = 60
    extra_headers: Dict[str, str] = field(default_factory=dict)


class ProviderError(RuntimeError):
    """Raised when a provider request fails."""


class ProviderManager:
    """Manages LLM providers, model discovery, streaming, and fallback."""

    def __init__(self, providers: Optional[List[ProviderConfig]] = None):
        self.providers: List[ProviderConfig] = providers or []
        self.active_index: int = 0

    @property
    def active_provider(self) -> Optional[ProviderConfig]:
        if not self.providers:
            return None
        return self.providers[self.active_index]

    def add_provider(self, config: ProviderConfig) -> None:
        self.providers.append(config)

    def switch_provider(self, name: str) -> ProviderConfig:
        for idx, p in enumerate(self.providers):
            if p.name == name:
                self.active_index = idx
                return p
        raise ProviderError(f"Unknown provider: {name}")

    def switch_model(self, model: str) -> None:
        if not self.active_provider:
            raise ProviderError("No active provider")
        self.active_provider.model = model

    def test_connection(self, provider: Optional[ProviderConfig] = None) -> Dict[str, Any]:
        """Check connectivity and available models for a provider without downloading anything."""
        target = provider or self.active_provider
        if not target:
            return {"ok": False, "error": "No provider configured", "models": []}
        try:
            models = self.discover_local_models(
                target.base_url,
                provider_type=target.provider_type,
                api_key=target.api_key,
            )
            return {"ok": True, "provider": target.name, "models": models}
        except Exception as exc:
            return {"ok": False, "provider": target.name, "error": str(exc), "models": []}

    def select_default_model(self, provider: Optional[ProviderConfig] = None) -> Optional[str]:
        """Automatically select the first available model if none is set."""
        target = provider or self.active_provider
        if not target:
            return None
        if target.model:
            return target.model
        models = self.discover_local_models(
            target.base_url,
            provider_type=target.provider_type,
            api_key=target.api_key,
        )
        if models:
            target.model = models[0]
            return target.model
        return None

    def discover_local_models(
        self,
        base_url: str,
        provider_type: str = "ollama",
        api_key: str = "",
    ) -> List[str]:
        """Discover available models from Ollama or OpenAI-compatible /v1/models."""
        url = base_url.rstrip("/")
        if provider_type == "ollama":
            endpoint = f"{url}/api/tags"
        else:
            endpoint = f"{url}/v1/models" if not url.endswith("/v1") else f"{url}/models"
        headers: Dict[str, str] = {"Accept": "application/json"}
        clean_key = (api_key or "").strip()
        if clean_key:
            headers["Authorization"] = f"Bearer {clean_key}"
        req = urllib.request.Request(endpoint, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return []
        if provider_type == "ollama":
            return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        return [m.get("id", "") for m in data.get("data", []) if m.get("id")]

    def _build_request(self, provider: ProviderConfig, messages: List[Dict[str, str]], stream: bool) -> urllib.request.Request:
        base = provider.base_url.rstrip("/")
        if provider.provider_type == "ollama":
            url = f"{base}/api/chat"
            payload = {"model": provider.model, "messages": messages, "stream": stream}
        else:
            url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
            payload = {"model": provider.model, "messages": messages, "stream": stream}
        headers = {"Content-Type": "application/json", **provider.extra_headers}
        clean_key = (provider.api_key or "").strip()
        if clean_key:
            headers["Authorization"] = f"Bearer {clean_key}"
        return urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")

    def chat(
        self,
        messages: List[Dict[str, str]],
        stream: bool = False,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Send chat messages with automatic provider fallback."""
        if not self.providers:
            raise ProviderError("No providers configured")

        errors: List[str] = []
        order = [self.active_index] + [i for i in range(len(self.providers)) if i != self.active_index]
        for idx in order:
            provider = self.providers[idx]
            try:
                if stream:
                    chunks: List[str] = []
                    for tok in self._stream_once(provider, messages):
                        chunks.append(tok)
                        if on_token:
                            on_token(tok)
                    self.active_index = idx
                    return "".join(chunks)
                result = self._complete_once(provider, messages)
                self.active_index = idx
                return result
            except Exception as exc:
                errors.append(f"{provider.name}: {exc}")
        raise ProviderError("All providers failed: " + "; ".join(errors))

    def _complete_once(self, provider: ProviderConfig, messages: List[Dict[str, str]]) -> str:
        req = self._build_request(provider, messages, stream=False)
        with urllib.request.urlopen(req, timeout=provider.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if provider.provider_type == "ollama":
            return data.get("message", {}).get("content") or ""
        choices = data.get("choices", [])
        if not choices:
            raise ProviderError("Empty choices in response")
        msg = choices[0].get("message") or {}
        content = msg.get("content")
        return content if isinstance(content, str) else ""

    def _stream_once(self, provider: ProviderConfig, messages: List[Dict[str, str]]) -> Iterator[str]:
        req = self._build_request(provider, messages, stream=True)
        with urllib.request.urlopen(req, timeout=provider.timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue
                if line.startswith("data: "):
                    line = line[6:].strip()
                if line == "[DONE]":
                    break
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if provider.provider_type == "ollama":
                    tok = data.get("message", {}).get("content") or ""
                else:
                    choices = data.get("choices", [])
                    delta = choices[0].get("delta") or {} if choices else {}
                    tok = delta.get("content") or ""
                if tok:
                    yield tok
