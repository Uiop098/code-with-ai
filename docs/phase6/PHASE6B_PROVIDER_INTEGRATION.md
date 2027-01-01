# Phase 6B — Provider & Obscura Integration

## Supported Backends
- **Ollama** (`http://127.0.0.1:11434`, `provider_type="ollama"`)
- **llama.cpp** (`http://127.0.0.1:8080`, `provider_type="openai"`)
- **OpenAI-compatible APIs** (configurable `base_url`, `api_key` via env/secrets, `timeout`)

## Key Capabilities
- `ProviderManager.test_connection()` and `select_default_model()` in `agent_providers.py`.
- `ObscuraAdapter` in `browser_tools/obscura_adapter.py` with SSRF protection (`validate_public_url`) and `PermissionManager` (`access_network`) enforcement.
- `HarnessExecutionLoop` in `agents/core/execution_loop.py` with `KeyboardInterrupt` (`Ctrl+C`) task cancellation and duplicate-action loop detection.

## Quick Local Test Commands
```bash
# Check Ollama
curl -s http://127.0.0.1:11434/api/tags
# Check llama.cpp
curl -s http://127.0.0.1:8080/v1/models
# Run full test suite
PYTHONPATH=/content/code-with-ai pytest -v tests/
```
