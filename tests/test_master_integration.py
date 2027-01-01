"""Master end-to-end integration tests verifying code_with_ai.py wiring."""

import http.server
import json
import threading
import code_with_ai as cwai


def test_providers_include_nvidia_ollama_llamacpp():
    cwai.sync_models_from_config(".")
    assert "nvidia" in cwai.PROVIDERS
    assert "ollama" in cwai.PROVIDERS
    assert "llamacpp" in cwai.PROVIDERS
    assert cwai.PROVIDERS["nvidia"]["default_model"] == "nvidia/nemotron-3.5-lightning-30b-a3b"
    assert "nvidia" in cwai.PROVIDER_ORDER


def test_init_commands_includes_registry_and_models():
    cmds = cwai._init_commands()
    for required in ("/models", "/effort", "/context", "/session", "/update", "/doctor", "/agents", "/multi-agent", "/agent"):
        assert required in cmds, f"Missing command in autocomplete: {required}"


def test_dispatch_commands_and_secret_masking(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "VERSION").write_text("1.0.0\n")
    session = {
        "provider_key": "nvidia",
        "provider": cwai.PROVIDERS["nvidia"],
        "api_key": "nvapi-SUPERSECRETKEY1234",
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "history": [],
        "reasoning_effort": "medium",
        "context_window": 32768,
    }
    cwai.dispatch_command("/models", session, {})
    cwai.dispatch_command("/status", session, {})
    cwai.dispatch_command("/effort high", session, {})
    cwai.dispatch_command("/context set 16384", session, {})
    cwai.dispatch_command("/multi-agent", session, {})

    out = capsys.readouterr().out
    assert "NVIDIA Nemotron" in out
    assert "nvapi-SUPERSECRETKEY1234" not in out
    assert "1234" in out
    assert session["reasoning_effort"] == "high"
    assert session["context_window"] == 16384


def test_dispatch_agent_end_to_end_with_mock_http(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "app.py").write_text("def inc(x):\n    return x + 1\n")
    (tmp_path / "test_app.py").write_text("from app import inc\n\ndef test_inc():\n    assert inc(1) == 2\n")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_POST(self):
            body = json.dumps({"choices": [{"message": {"content": json.dumps({"action": "finish", "arguments": {}})}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        session = {
            "provider_key": "custom",
            "provider": {"name": "Mock", "type": "openai", "endpoint": f"http://127.0.0.1:{port}/v1/chat/completions"},
            "api_key": "test",
            "model": "mock-model",
            "history": [],
        }
        cwai.dispatch_command("/agent Verify app tests", session, {})
    finally:
        srv.shutdown()
        srv.server_close()
