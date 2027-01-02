"""Tests for the Claude Code / Antigravity style TUI module and agent event hooks."""

from __future__ import annotations

import json
import os
import threading
import http.server

import tui_app
from agents.core.execution_loop import HarnessExecutionLoop
from agent_providers import ProviderConfig, ProviderManager


def _flat(frags):
    return "".join(text for _, text in frags)


def test_modes_and_themes():
    state = tui_app.TUIState()
    assert state.mode == "CHAT"
    assert state.cycle_mode() == "AGENT"
    assert state.cycle_mode() == "PLAN"
    assert state.cycle_mode() == "SHELL"
    assert state.cycle_mode() == "CHAT"

    assert state.theme == "claude"
    assert state.set_theme("antigravity") is True
    assert state.theme == "antigravity"
    assert state.set_theme("midnight") is True
    assert state.set_theme("nonexistent") is False
    assert state.theme == "midnight"


def test_mask_api_key():
    assert tui_app.mask_api_key("") == "(none)"
    assert tui_app.mask_api_key("anonymous") == "not required (local/free)"
    assert tui_app.mask_api_key("1234") == "configured (****)"
    masked = tui_app.mask_api_key("nvapi-SUPERSECRETKEY9876")
    assert "SUPERSECRETKEY" not in masked
    assert "9876" in masked


def test_context_usage_and_meter():
    history = [{"role": "user", "content": "a" * 4000}]
    attached = {"/tmp/x.py": {"lang": "python", "content": "b" * 4000}}
    used, limit, ratio = tui_app.compute_context_usage(history, attached, 10000)
    assert used == 2000
    assert limit == 10000
    assert 0.19 <= ratio <= 0.21

    filled, empty, bar_ratio = tui_app.format_context_meter(used, limit, width=10)
    assert len(filled) + len(empty) == 10
    assert filled == "██"
    assert 0.19 <= bar_ratio <= 0.21


def test_diff_helpers_and_rendering():
    diff = tui_app.make_unified_diff("a\nb\n", "a\nc\nd\n", "app.py")
    added, removed = tui_app.compute_diff_stats(diff)
    assert added == 2
    assert removed == 1

    rendered = _flat(tui_app.render_diff_lines(diff, width=80))
    assert "+c" in rendered
    assert "-b" in rendered
    assert "@@" in rendered


def test_markdown_and_code_block_rendering():
    md = "# Title\n\nSome **bold** and `inline()` text.\n\n- bullet item\n\n```python\ndef hi():\n    return 1\n```\n"
    text = _flat(tui_app.render_markdown_lines(md, width=80))
    assert "Title" in text
    assert "bold" in text
    assert "inline()" in text
    assert "bullet item" in text
    assert "python" in text
    assert "def hi():" in text


def test_welcome_card_responsive_widths():
    state = tui_app.TUIState(root_dir="/tmp/myproj", version="v2.1.0", git_branch="main", git_dirty=True)
    wide = _flat(tui_app.render_welcome_card(state, "NVIDIA Nemotron", "nvidia/nemotron-3.5-lightning-30b-a3b", "high", width=100))
    narrow = _flat(tui_app.render_welcome_card(state, "NVIDIA Nemotron", "nvidia/nemotron-3.5-lightning-30b-a3b", "high", width=46))
    assert "Code With AI v2.1.0" in wide
    assert "main*" in wide
    assert "myproj/" in wide
    assert "Code With AI v2.1.0" in narrow
    assert "main*" in narrow


def test_tool_card_collapsed_and_expanded():
    state = tui_app.TUIState(collapsed_tools=True)
    body = "\n".join(f"line {i}" for i in range(10))
    entry = tui_app.TranscriptEntry(kind="tool", title="Run Tests", content=body, status="done", meta={"arg": "pytest", "elapsed": 0.42})
    collapsed_txt = _flat(tui_app.render_entry(entry, state, "Mock", "mock-1", "medium", width=80))
    assert "✓ Run Tests(pytest)" in collapsed_txt
    assert "0.42s" in collapsed_txt
    assert "more lines" in collapsed_txt

    state.collapsed_tools = False
    expanded_txt = _flat(tui_app.render_entry(entry, state, "Mock", "mock-1", "medium", width=80))
    assert "line 9" in expanded_txt
    assert "more lines" not in expanded_txt


def test_status_and_keybinds_bars():
    state = tui_app.TUIState(mode="AGENT", git_branch="feat/tui", git_dirty=False, auto_approve=True)
    bar = _flat(tui_app.render_status_bar(state, "NVIDIA", "nemotron-3.5", "high", 2, 2000, 10000, "sess_123456", width=110))
    assert "AGENT" in bar
    assert "nemotron-3.5" in bar
    assert "feat/tui" in bar
    assert "2f" in bar
    assert "auto" in bar
    assert "20%" in bar
    assert "123456" in bar

    hints = _flat(tui_app.render_keybinds_bar(state, width=100))
    assert "Shift+Tab" in hints
    assert "Ctrl+G" in hints
    assert "Ctrl+P" in hints


def test_command_and_at_file_suggestions(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    (tmp_path / "utils").mkdir()
    (tmp_path / "utils" / "helper.py").write_text("y = 2\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("ignored\n")

    files = tui_app.collect_workspace_files(str(tmp_path))
    assert "app.py" in files
    assert "utils/helper.py" in files
    assert all(not f.startswith(".git") for f in files)

    assert tui_app.extract_at_token("explain @hel") == "hel"
    assert tui_app.extract_at_token("no mention here") is None
    assert tui_app.filter_file_suggestions("hel", files) == ["utils/helper.py"]

    mod_matches = tui_app.filter_slash_commands("/mod", tui_app.DEFAULT_SLASH_COMMANDS)
    names = [c for c, _ in mod_matches]
    assert "/models" in names
    assert "/model" in names
    assert "/mode" in names


def test_execution_loop_emits_events(tmp_path):
    (tmp_path / "sample.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "test_sample.py").write_text("from sample import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")

    responses = [
        {"action": "read_file", "arguments": {"path": "sample.py"}, "reason": "Inspect sample"},
        {"action": "finish", "arguments": {}, "reason": "Looks good"},
    ]
    call_idx = {"i": 0}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            payload = responses[min(call_idx["i"], len(responses) - 1)]
            call_idx["i"] += 1
            body = json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    events = []
    try:
        pm = ProviderManager([ProviderConfig(name="Mock", base_url=f"http://127.0.0.1:{port}/v1", api_key="test", model="mock")])
        loop = HarnessExecutionLoop(str(tmp_path), pm, event_cb=events.append)
        passed, _task, _rep = loop.run("ev_test", "Check sample.py")
        assert passed is True
    finally:
        srv.shutdown()
        srv.server_close()

    event_types = [e["type"] for e in events]
    assert "start" in event_types
    assert "thinking" in event_types
    assert "tool_start" in event_types
    assert "tool_done" in event_types
    assert "done" in event_types
    read_ev = next(e for e in events if e["type"] == "tool_done" and e["action"] == "read_file")
    assert read_ev["ok"] is True
    assert "def add" in read_ev["output"]


def test_input_history_and_run_tui_non_tty():
    state = tui_app.TUIState()
    state.push_history("hello")
    state.push_history("hello")  # deduplicate consecutive
    state.push_history("world")
    assert state.input_history == ["hello", "world"]

    # Non-TTY fallback should return "classic" safely without crashing
    res = tui_app.run_tui(session={"history": []})
    assert res == "classic"
