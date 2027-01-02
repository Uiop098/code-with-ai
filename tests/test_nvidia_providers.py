"""Regression tests for NVIDIA Nemotron / OpenAI-compatible provider hardening."""

from __future__ import annotations

import http.server
import json
import threading

from agent_model_config import ModelConfigManager
from agent_providers import ProviderConfig, ProviderManager, parse_constrained_action


def test_model_config_strips_nvidia_key_whitespace(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "  nvapi-TESTKEY123456\n")
    mgr = ModelConfigManager(str(tmp_path))
    mgr.add_model({
        "id": "nvidia-nemotron",
        "name": "NVIDIA Nemotron",
        "provider": "nvidia",
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "auth": {"type": "bearer", "secret_ref": "NVIDIA_API_KEY"},
        "enabled": True,
    })
    pc = mgr.to_provider_config("nvidia-nemotron")
    assert pc.api_key == "nvapi-TESTKEY123456"


def test_parse_constrained_action_handles_none_and_empty():
    assert parse_constrained_action(None) is None  # type: ignore[arg-type]
    assert parse_constrained_action("") is None
    assert parse_constrained_action('{"action": "finish", "arguments": {}}')["action"] == "finish"


def test_provider_manager_sends_stripped_auth_and_handles_null_content():
    captured_headers = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            captured_headers["models_auth"] = self.headers.get("Authorization")
            body = json.dumps({"data": [{"id": "nvidia/nemotron-3.5-lightning-30b-a3b"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            captured_headers["chat_auth"] = self.headers.get("Authorization")
            body_raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            req = json.loads(body_raw.decode("utf-8"))
            if req.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"choices":[{"delta":{"content":null}}]}\n\n')
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\n')
                self.wfile.write(b"data: [DONE]\n\n")
                return
            payload = {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "reasoning_content": "thinking...",
                        }
                    }
                ]
            }
            out = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        pm = ProviderManager([
            ProviderConfig(
                name="nvidia",
                base_url=f"http://127.0.0.1:{port}/v1",
                api_key="nvapi-SECRET\n",
                model="",
            )
        ])
        conn = pm.test_connection()
        assert conn["ok"] is True
        assert conn["models"] == ["nvidia/nemotron-3.5-lightning-30b-a3b"]
        assert captured_headers["models_auth"] == "Bearer nvapi-SECRET"

        selected = pm.select_default_model()
        assert selected == "nvidia/nemotron-3.5-lightning-30b-a3b"

        reply = pm.chat([{"role": "user", "content": "hi"}])
        assert reply == ""
        assert captured_headers["chat_auth"] == "Bearer nvapi-SECRET"

        streamed = pm.chat([{"role": "user", "content": "hi"}], stream=True)
        assert streamed == "OK"
    finally:
        srv.shutdown()
        srv.server_close()
