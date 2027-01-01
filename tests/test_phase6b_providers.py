"""Phase 6B tests: mock HTTP provider server, Obscura SSRF/permissions, Ctrl+C, and loop guard."""

import http.server
import json
import threading
import pytest

from agent_providers import ProviderConfig, ProviderManager
from agents.core.execution_loop import HarnessExecutionLoop
from browser_tools.obscura_adapter import BrowserPage, BrowserSecurityError, ObscuraAdapter
from permission_manager.core.permission_registry import PermissionManager


class _MockHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "mock-coder-7b"}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/v1/chat/completions":
            body = json.dumps({"choices": [{"message": {"content": "MOCK_HTTP_OK"}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)


def test_mock_http_provider_discovery_and_chat():
    srv = http.server.HTTPServer(("127.0.0.1", 0), _MockHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        pm = ProviderManager([ProviderConfig(name="local", base_url=f"http://127.0.0.1:{port}")])
        conn = pm.test_connection()
        assert conn["ok"] is True
        assert pm.select_default_model() == "mock-coder-7b"
        assert pm.chat([{"role": "user", "content": "hi"}]) == "MOCK_HTTP_OK"
    finally:
        srv.shutdown()
        srv.server_close()


def test_obscura_ssrf_and_permission_enforcement():
    pm = PermissionManager(approval_cb=lambda _: False)
    adapter = ObscuraAdapter(permissions=pm, transport=lambda u: BrowserPage(url=u, text="ok"))
    with pytest.raises(BrowserSecurityError):
        adapter.navigate("http://127.0.0.1:8080/admin")
    with pytest.raises(BrowserSecurityError):
        adapter.navigate("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(BrowserSecurityError):
        adapter.navigate("https://example.com")  # access_network denied
    pm.grant("access_network", "project", actor="user")
    page = adapter.navigate("https://example.com")
    assert page.url == "https://example.com"


def test_ctrl_c_cancellation_preserves_state(tmp_path):
    class InterruptProvider(ProviderManager):
        def __init__(self):
            super().__init__([ProviderConfig("i", "http://localhost", model="m")])
        def chat(self, messages, stream=False, on_token=None):
            raise KeyboardInterrupt()

    loop = HarnessExecutionLoop(str(tmp_path), InterruptProvider())
    ok, task, rep = loop.run("cancel_1", "Interrupted task", require_tests=False)
    assert ok is False
    assert task.status == "cancelled"
    assert "Ctrl+C" in rep.reason
