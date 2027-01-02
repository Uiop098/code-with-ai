#!/usr/bin/env python3
"""Modern coding-CLI TUI for Code With AI (Claude Code / Antigravity style).

Uses ``prompt_toolkit`` (already required by ``code_with_ai.py``) with zero
extra mandatory dependencies. All state, theming, markdown/diff/tool-card
rendering, completion filtering, and context calculations are pure Python so
they can be unit-tested headlessly without a TTY.
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from prompt_toolkit.application import Application
    from prompt_toolkit.application.current import get_app
    from prompt_toolkit.buffer import Buffer
    from prompt_toolkit.formatted_text import ANSI, to_formatted_text
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout.containers import (
        ConditionalContainer,
        Float,
        FloatContainer,
        HSplit,
        Window,
        WindowAlign,
    )
    from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
    from prompt_toolkit.layout.dimension import Dimension
    from prompt_toolkit.layout.layout import Layout
    from prompt_toolkit.filters import Condition
    from prompt_toolkit.mouse_events import MouseEventType
    from prompt_toolkit.styles import Style

    HAS_PROMPT_TOOLKIT = True
except ImportError:  # pragma: no cover - graceful fallback for headless tests
    HAS_PROMPT_TOOLKIT = False

try:
    from pygments import highlight as _pyg_highlight
    from pygments.formatters import Terminal256Formatter as _PygFormatter
    from pygments.lexers import TextLexer as _TextLexer
    from pygments.lexers import get_lexer_by_name as _get_lexer_by_name
    from pygments.styles import get_style_by_name as _get_style_by_name

    HAS_PYGMENTS = True
except ImportError:  # pragma: no cover
    HAS_PYGMENTS = False


# ═══════════════════════════════════════════════════════════════════════════════
# Constants, Modes, Spinner & Themes
# ═══════════════════════════════════════════════════════════════════════════════

MODES: Tuple[str, ...] = ("CHAT", "AGENT", "PLAN", "SHELL")
EFFORT_LEVELS: Tuple[str, ...] = ("low", "medium", "high", "extra-high")
SPINNER_FRAMES: Tuple[str, ...] = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

MODE_DESCRIPTIONS: Dict[str, str] = {
    "CHAT": "Conversational coding assistant",
    "AGENT": "Autonomous tool-using loop with live diffs & approvals",
    "PLAN": "Read-only structured planning mode",
    "SHELL": "Direct workspace shell command execution",
}

THEMES: Dict[str, Dict[str, str]] = {
    "claude": {
        "brand": "#d97757 bold",
        "accent": "#d97757",
        "accent_soft": "#e8a88d",
        "border": "#4b5563",
        "border_focus": "#d97757",
        "border_modal": "#d97757",
        "title": "#f3f4f6 bold",
        "text": "#e5e7eb",
        "muted": "#7c8594",
        "user_bar": "#d97757 bold",
        "user_text": "#f9fafb",
        "user_bg": "bg:#26262b",
        "ai_dot": "#d97757 bold",
        "code": "#98c379",
        "code_inline": "#e5c07b bg:#2a2d34",
        "code_border": "#3e4451",
        "code_lang": "#7c8594 italic",
        "heading": "#f3f4f6 bold",
        "bold": "#f9fafb bold",
        "info": "#61afef",
        "ok": "#6bbf7a",
        "ok_bold": "#6bbf7a bold",
        "warn": "#e5b567",
        "warn_bold": "#e5b567 bold",
        "err": "#e06c75",
        "err_bold": "#e06c75 bold",
        "tool_name": "#f3f4f6 bold",
        "tool_arg": "#9ca3af",
        "tool_tree": "#4b5563",
        "diff_add": "#6bbf7a bg:#1b2c21",
        "diff_del": "#e06c75 bg:#301d20",
        "diff_hunk": "#61afef",
        "diff_hdr": "#9ca3af bold",
        "status_bg": "bg:#1f2329 #9ca3af",
        "status_mode_chat": "bg:#2e3440 #e5e7eb bold",
        "status_mode_agent": "bg:#d97757 #111317 bold",
        "status_mode_plan": "bg:#61afef #111317 bold",
        "status_mode_shell": "bg:#e5b567 #111317 bold",
        "status_key": "#f3f4f6 bold",
        "status_ok": "#6bbf7a",
        "status_warn": "#e5b567",
        "status_err": "#e06c75",
        "status_muted": "#6b7280",
        "meter_fill": "#d97757",
        "meter_empty": "#374151",
        "hint": "#6b7280",
        "hint_key": "#cbd5e1 bold",
        "suggest_bg": "bg:#1c1f26",
        "suggest_sel": "bg:#2f3644 #f9fafb bold",
        "suggest_cmd": "#d97757 bold",
        "suggest_desc": "#9ca3af",
        "modal_bg": "bg:#1a1d24",
        "modal_title": "#f9fafb bold",
        "modal_sel": "bg:#323846 #f9fafb bold",
        "input_prompt": "#d97757 bold",
        "input_text": "#f3f4f6",
        "thinking": "#d97757 bold",
        "thinking_text": "#9ca3af italic",
    },
    "antigravity": {
        "brand": "#60a5fa bold",
        "accent": "#60a5fa",
        "accent_soft": "#a78bfa",
        "border": "#334155",
        "border_focus": "#60a5fa",
        "border_modal": "#a78bfa",
        "title": "#f8fafc bold",
        "text": "#e2e8f0",
        "muted": "#64748b",
        "user_bar": "#a78bfa bold",
        "user_text": "#f8fafc",
        "user_bg": "bg:#1e2433",
        "ai_dot": "#60a5fa bold",
        "code": "#38bdf8",
        "code_inline": "#a5b4fc bg:#1e293b",
        "code_border": "#334155",
        "code_lang": "#64748b italic",
        "heading": "#f8fafc bold",
        "bold": "#f8fafc bold",
        "info": "#38bdf8",
        "ok": "#34d399",
        "ok_bold": "#34d399 bold",
        "warn": "#fbbf24",
        "warn_bold": "#fbbf24 bold",
        "err": "#f87171",
        "err_bold": "#f87171 bold",
        "tool_name": "#f8fafc bold",
        "tool_arg": "#94a3b8",
        "tool_tree": "#475569",
        "diff_add": "#34d399 bg:#102920",
        "diff_del": "#f87171 bg:#2f171b",
        "diff_hunk": "#38bdf8",
        "diff_hdr": "#94a3b8 bold",
        "status_bg": "bg:#0f172a #94a3b8",
        "status_mode_chat": "bg:#1e293b #e2e8f0 bold",
        "status_mode_agent": "bg:#60a5fa #0f172a bold",
        "status_mode_plan": "bg:#a78bfa #0f172a bold",
        "status_mode_shell": "bg:#fbbf24 #0f172a bold",
        "status_key": "#f8fafc bold",
        "status_ok": "#34d399",
        "status_warn": "#fbbf24",
        "status_err": "#f87171",
        "status_muted": "#64748b",
        "meter_fill": "#60a5fa",
        "meter_empty": "#334155",
        "hint": "#64748b",
        "hint_key": "#cbd5e1 bold",
        "suggest_bg": "bg:#0f172a",
        "suggest_sel": "bg:#1e293b #f8fafc bold",
        "suggest_cmd": "#60a5fa bold",
        "suggest_desc": "#94a3b8",
        "modal_bg": "bg:#0f172a",
        "modal_title": "#f8fafc bold",
        "modal_sel": "bg:#1e293b #f8fafc bold",
        "input_prompt": "#a78bfa bold",
        "input_text": "#f8fafc",
        "thinking": "#60a5fa bold",
        "thinking_text": "#94a3b8 italic",
    },
    "midnight": {
        "brand": "ansicyan bold",
        "accent": "ansicyan",
        "accent_soft": "ansimagenta",
        "border": "ansibrightblack",
        "border_focus": "ansicyan",
        "border_modal": "ansicyan",
        "title": "ansiwhite bold",
        "text": "ansiwhite",
        "muted": "ansibrightblack",
        "user_bar": "ansicyan bold",
        "user_text": "ansiwhite bold",
        "user_bg": "",
        "ai_dot": "ansimagenta bold",
        "code": "ansigreen",
        "code_inline": "ansiyellow",
        "code_border": "ansibrightblack",
        "code_lang": "ansibrightblack italic",
        "heading": "ansiwhite bold",
        "bold": "ansiwhite bold",
        "info": "ansicyan",
        "ok": "ansigreen",
        "ok_bold": "ansigreen bold",
        "warn": "ansiyellow",
        "warn_bold": "ansiyellow bold",
        "err": "ansired",
        "err_bold": "ansired bold",
        "tool_name": "ansiwhite bold",
        "tool_arg": "ansibrightblack",
        "tool_tree": "ansibrightblack",
        "diff_add": "ansigreen",
        "diff_del": "ansired",
        "diff_hunk": "ansicyan",
        "diff_hdr": "ansiwhite bold",
        "status_bg": "reverse",
        "status_mode_chat": "ansicyan bold reverse",
        "status_mode_agent": "ansimagenta bold reverse",
        "status_mode_plan": "ansiblue bold reverse",
        "status_mode_shell": "ansiyellow bold reverse",
        "status_key": "bold",
        "status_ok": "ansigreen",
        "status_warn": "ansiyellow",
        "status_err": "ansired",
        "status_muted": "ansibrightblack",
        "meter_fill": "ansicyan",
        "meter_empty": "ansibrightblack",
        "hint": "ansibrightblack",
        "hint_key": "ansiwhite bold",
        "suggest_bg": "",
        "suggest_sel": "reverse bold",
        "suggest_cmd": "ansicyan bold",
        "suggest_desc": "ansibrightblack",
        "modal_bg": "",
        "modal_title": "ansicyan bold",
        "modal_sel": "reverse bold",
        "input_prompt": "ansicyan bold",
        "input_text": "ansiwhite",
        "thinking": "ansicyan bold",
        "thinking_text": "ansibrightblack",
    },
}

DEFAULT_SLASH_COMMANDS: List[Tuple[str, str]] = [
    ("/help", "Show commands and keybindings"),
    ("/agent", "Run autonomous coding agent task"),
    ("/models", "Open interactive model & provider picker"),
    ("/model", "Switch active model"),
    ("/provider", "Switch AI provider"),
    ("/key", "Update API key for current provider"),
    ("/effort", "Set reasoning effort (low|medium|high|extra-high)"),
    ("/context", "Show or set context window tokens"),
    ("/mode", "Switch mode (chat|agent|plan|shell)"),
    ("/theme", "Switch TUI theme (claude|antigravity|midnight)"),
    ("/files", "Open file browser & attach files to context"),
    ("/attach", "Attach a file to AI context"),
    ("/detach", "Detach file(s) from AI context (or 'all')"),
    ("/expand", "Toggle expanded/collapsed tool details"),
    ("/status", "Show session, provider, and masked key status"),
    ("/sessions", "List or resume saved sessions"),
    ("/clear", "Clear transcript and conversation history"),
    ("/retry", "Resend the last user message"),
    ("/copy", "Copy last AI reply to clipboard"),
    ("/run", "Run a file with its compiler/interpreter"),
    ("/edit", "AI edit a file with diff preview"),
    ("/new", "AI create a new file"),
    ("/debug", "AI debug a file with line numbers"),
    ("/explain", "AI explain a file or folder"),
    ("/test", "Run project test suite"),
    ("/rollback", "Rollback the latest agent checkpoint"),
    ("/index", "Update project symbol index"),
    ("/map", "Show project architecture summary"),
    ("/symbols", "Search project symbols"),
    ("/memory", "Inspect or clear project memory"),
    ("/git", "Run git shortcut (status/diff/log/add/commit)"),
    ("/doctor", "Run environment and repo diagnostics"),
    ("/agents", "List registered multi-agent roles"),
    ("/multi-agent", "Inspect multi-agent coordinator"),
    ("/skills", "List available agent skills"),
    ("/rules", "List active rules"),
    ("/permissions", "Inspect or update permissions"),
    ("/version", "Show version and git revision"),
    ("/update", "Check for updates"),
    ("/classic", "Return to classic line-mode CLI"),
    ("/exit", "Quit Code With AI"),
]

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
INLINE_MD_RE = re.compile(r"(\*\*[^*\n]+\*\*|`[^`\n]+`)")

IGNORED_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".pytest_cache",
    ".mypy_cache",
    ".code_ai_checkpoints",
    "dist",
    "build",
}


# ═══════════════════════════════════════════════════════════════════════════════
# Pure Helper Functions (Headless-Testable)
# ═══════════════════════════════════════════════════════════════════════════════


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from text."""
    return ANSI_RE.sub("", text or "")


def mask_api_key(raw_key: str) -> str:
    """Safely mask API keys for display in TUI views."""
    if not raw_key:
        return "(none)"
    if raw_key == "anonymous":
        return "not required (local/free)"
    if len(raw_key) <= 4:
        return "configured (****)"
    return f"configured (****...{raw_key[-4:]})"


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimate (~4 characters per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def compute_context_usage(
    history: List[Dict[str, str]],
    attached_files: Dict[str, Any],
    context_window: int,
) -> Tuple[int, int, float]:
    """Return ``(used_tokens, max_tokens, ratio_0_to_1)``."""
    total_chars = 0
    for msg in history or []:
        total_chars += len(str(msg.get("content", "")))
    for info in (attached_files or {}).values():
        if isinstance(info, dict):
            total_chars += len(str(info.get("content", "")))
        else:
            total_chars += len(str(info))
    used = estimate_tokens("x" * total_chars) if total_chars else 0
    limit = max(1024, int(context_window or 32768))
    ratio = min(1.0, used / limit)
    return used, limit, ratio


def format_token_count(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k" if n < 100000 else f"{n // 1000}k"
    return str(n)


def format_context_meter(used: int, limit: int, width: int = 8) -> Tuple[str, str, float]:
    """Return ``(filled_bar, empty_bar, ratio)`` for the status bar."""
    ratio = min(1.0, max(0.0, used / max(1, limit)))
    filled = int(round(ratio * width))
    return "█" * filled, "░" * max(0, width - filled), ratio


def compute_diff_stats(diff_text: str) -> Tuple[int, int]:
    """Count added and removed lines in a unified diff string."""
    added = 0
    removed = 0
    for line in (diff_text or "").splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return added, removed


def make_unified_diff(old_text: str, new_text: str, rel_path: str = "file") -> str:
    """Build a unified diff string comparing old and new file contents."""
    return "".join(
        difflib.unified_diff(
            (old_text or "").splitlines(keepends=True),
            (new_text or "").splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
        )
    )


def detect_git_info(root_dir: str) -> Tuple[str, bool]:
    """Return ``(branch_name, is_dirty)`` cleanly without raising."""
    try:
        br = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=root_dir,
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        branch = br.stdout.strip() if br.returncode == 0 else ""
        if not branch:
            return "", False
        st = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root_dir,
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        dirty = bool(st.stdout.strip()) if st.returncode == 0 else False
        return branch, dirty
    except Exception:
        return "", False


def read_app_version(root_dir: str) -> str:
    vpath = os.path.join(root_dir, "VERSION")
    try:
        if os.path.exists(vpath):
            with open(vpath, "r", encoding="utf-8") as f:
                ver = f.read().strip()
            if ver:
                return ver if ver.startswith("v") else f"v{ver}"
    except OSError:
        pass
    return "v1.0.0"


def collect_workspace_files(root_dir: str, limit: int = 400) -> List[str]:
    """List workspace-relative file paths for ``@file`` autocomplete."""
    results: List[str] = []
    root_abs = os.path.abspath(root_dir)
    for cur, dirs, files in os.walk(root_abs):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".code_ai"))
        for fname in sorted(files):
            rel = os.path.relpath(os.path.join(cur, fname), root_abs)
            results.append(rel.replace(os.sep, "/"))
            if len(results) >= limit:
                return results
    return results


def filter_slash_commands(
    query: str,
    commands: List[Tuple[str, str]],
    limit: int = 8,
) -> List[Tuple[str, str]]:
    """Filter slash commands by prefix first, then substring in name/description."""
    q = (query or "").strip().lower()
    if not q.startswith("/"):
        return []
    needle = q.split()[0]
    prefix = [(c, d) for c, d in commands if c.lower().startswith(needle)]
    seen = {c for c, _ in prefix}
    sub = [
        (c, d)
        for c, d in commands
        if c not in seen and (needle[1:] in c.lower() or (len(needle) > 1 and needle[1:] in d.lower()))
    ]
    return (prefix + sub)[:limit]


def extract_at_token(text_before_cursor: str) -> Optional[str]:
    """Return the active ``@query`` token before cursor if any."""
    m = re.search(r"(?:^|\s)@([^\s@]*)$", text_before_cursor or "")
    return m.group(1) if m else None


def filter_file_suggestions(
    query: str,
    files: List[str],
    limit: int = 8,
) -> List[str]:
    """Filter workspace paths matching an ``@file`` query."""
    q = (query or "").lower()
    if not q:
        return files[:limit]
    starts = [f for f in files if os.path.basename(f).lower().startswith(q) or f.lower().startswith(q)]
    seen = set(starts)
    contains = [f for f in files if f not in seen and q in f.lower()]
    return (starts + contains)[:limit]


def _wrap_preserving_words(text: str, width: int) -> List[str]:
    width = max(12, width)
    out: List[str] = []
    for raw_line in (text or "").splitlines() or [""]:
        if not raw_line.strip():
            out.append("")
            continue
        wrapped = textwrap.wrap(
            raw_line,
            width=width,
            replace_whitespace=False,
            drop_whitespace=False,
            break_long_words=True,
            break_on_hyphens=False,
        )
        out.extend(wrapped or [raw_line])
    return out


def highlight_code_to_fragments(code: str, lang: str) -> List[Tuple[str, str]]:
    """Highlight code using Pygments if available, else return plain code tuples."""
    if HAS_PYGMENTS and code.strip():
        try:
            lexer = _get_lexer_by_name(lang or "text", stripall=False)
        except Exception:
            lexer = _TextLexer()
        try:
            ansi_text = _pyg_highlight(code, lexer, _PygFormatter(style=_get_style_by_name("monokai")))
            if HAS_PROMPT_TOOLKIT:
                return list(to_formatted_text(ANSI(ansi_text)))
            return [("class:code", strip_ansi(ansi_text))]
        except Exception:
            pass
    return [("class:code", code)]


# ═══════════════════════════════════════════════════════════════════════════════
# Data Model
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class TranscriptEntry:
    kind: str  # welcome | user | assistant | tool | diff | system | error | shell | plan
    title: str = ""
    content: str = ""
    status: str = "done"  # done | running | error | pending
    meta: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ApprovalRequest:
    title: str
    detail: str = ""
    diff: str = ""
    decision: Optional[str] = None  # allow | always | deny
    event: threading.Event = field(default_factory=threading.Event)


@dataclass
class TUIState:
    root_dir: str = "."
    version: str = "v1.0.0"
    mode: str = "CHAT"
    theme: str = "claude"
    entries: List[TranscriptEntry] = field(default_factory=list)
    input_history: List[str] = field(default_factory=list)
    history_idx: Optional[int] = None
    history_draft: str = ""
    busy: bool = False
    busy_label: str = ""
    busy_started: float = 0.0
    spinner_idx: int = 0
    scroll_offset: int = 0
    auto_scroll: bool = True
    collapsed_tools: bool = True
    overlay: Optional[str] = None  # None | palette | models | effort | files | help | sessions | approval
    overlay_index: int = 0
    overlay_filter: str = ""
    overlay_items: List[Dict[str, Any]] = field(default_factory=list)
    file_browser_dir: str = "."
    approval: Optional[ApprovalRequest] = None
    pending_exit_ts: float = 0.0
    git_branch: str = ""
    git_dirty: bool = False
    auto_approve: bool = False
    workspace_files: List[str] = field(default_factory=list)
    suggest_index: int = 0
    exit_reason: Optional[str] = None  # None | exit | classic

    def cycle_mode(self) -> str:
        idx = MODES.index(self.mode) if self.mode in MODES else 0
        self.mode = MODES[(idx + 1) % len(MODES)]
        return self.mode

    def set_theme(self, theme_name: str) -> bool:
        name = (theme_name or "").strip().lower()
        if name in THEMES:
            self.theme = name
            return True
        return False

    def add_entry(
        self,
        kind: str,
        title: str = "",
        content: str = "",
        status: str = "done",
        meta: Optional[Dict[str, Any]] = None,
    ) -> TranscriptEntry:
        entry = TranscriptEntry(
            kind=kind,
            title=title,
            content=content,
            status=status,
            meta=dict(meta or {}),
        )
        self.entries.append(entry)
        if self.auto_scroll:
            self.scroll_offset = 0
        return entry

    def push_history(self, text: str) -> None:
        t = text.strip()
        if not t:
            return
        if not self.input_history or self.input_history[-1] != t:
            self.input_history.append(t)
        if len(self.input_history) > 200:
            self.input_history = self.input_history[-200:]
        self.history_idx = None
        self.history_draft = ""

    def spinner_char(self) -> str:
        return SPINNER_FRAMES[self.spinner_idx % len(SPINNER_FRAMES)]


# ═══════════════════════════════════════════════════════════════════════════════
# Rendering Helpers (Formatted Text Fragments)
# ═══════════════════════════════════════════════════════════════════════════════

Fragments = List[Tuple[str, str]]


def _nl(out: Fragments) -> None:
    out.append(("", "\n"))


def _render_inline_md(text: str, base_style: str = "class:text") -> Fragments:
    """Render inline ``**bold**`` and `` `code` `` markdown spans."""
    parts: Fragments = []
    pos = 0
    for m in INLINE_MD_RE.finditer(text):
        if m.start() > pos:
            parts.append((base_style, text[pos : m.start()]))
        tok = m.group(0)
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            parts.append(("class:bold", tok[2:-2]))
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            parts.append(("class:code_inline", f" {tok[1:-1]} "))
        else:
            parts.append((base_style, tok))
        pos = m.end()
    if pos < len(text):
        parts.append((base_style, text[pos:]))
    return parts


def render_markdown_lines(text: str, width: int) -> Fragments:
    """Render markdown-lite text with syntax-highlighted fenced code blocks."""
    out: Fragments = []
    inner_w = max(20, width - 4)
    chunks = re.split(r"(```[^\n]*\n.*?```)", text or "", flags=re.DOTALL)
    for chunk in chunks:
        if not chunk:
            continue
        fence = re.match(r"```([^\n]*)\n(.*?)```", chunk, re.DOTALL)
        if fence:
            lang = fence.group(1).strip() or "text"
            code = fence.group(2).rstrip("\n")
            box_w = max(16, min(width - 6, 96))
            hdr_label = f" {lang} "
            fill = max(1, box_w - len(hdr_label) - 1)
            out.append(("class:code_border", "   ╭─"))
            out.append(("class:code_lang", hdr_label))
            out.append(("class:code_border", "─" * fill + "╮"))
            _nl(out)
            highlighted = highlight_code_to_fragments(code, lang)
            line_buf: Fragments = []
            for sty, txt in highlighted:
                segs = txt.split("\n")
                for i, seg in enumerate(segs):
                    if seg:
                        line_buf.append((sty, seg))
                    if i < len(segs) - 1:
                        out.append(("class:code_border", "   │ "))
                        out.extend(line_buf)
                        _nl(out)
                        line_buf = []
            if line_buf or not code:
                out.append(("class:code_border", "   │ "))
                out.extend(line_buf)
                _nl(out)
            out.append(("class:code_border", "   ╰" + "─" * (box_w + 1) + "╯"))
            _nl(out)
            continue

        for raw_line in chunk.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                _nl(out)
                continue
            if stripped.startswith("### "):
                out.append(("class:heading", "   " + stripped[4:]))
                _nl(out)
            elif stripped.startswith("## "):
                out.append(("class:heading", "   " + stripped[3:]))
                _nl(out)
            elif stripped.startswith("# "):
                out.append(("class:brand", "   " + stripped[2:]))
                _nl(out)
            elif re.match(r"^[-*•]\s+", stripped):
                body = re.sub(r"^[-*•]\s+", "", stripped)
                wrapped = _wrap_preserving_words(body, inner_w - 2)
                for idx, wline in enumerate(wrapped):
                    if idx == 0:
                        out.append(("class:accent", "   • "))
                    else:
                        out.append(("", "     "))
                    out.extend(_render_inline_md(wline, "class:text"))
                    _nl(out)
            elif re.match(r"^\d+\.\s+", stripped):
                m = re.match(r"^(\d+\.\s+)(.*)$", stripped)
                assert m is not None
                prefix, body = m.group(1), m.group(2)
                wrapped = _wrap_preserving_words(body, inner_w - len(prefix))
                for idx, wline in enumerate(wrapped):
                    if idx == 0:
                        out.append(("class:accent", f"   {prefix}"))
                    else:
                        out.append(("", "   " + " " * len(prefix)))
                    out.extend(_render_inline_md(wline, "class:text"))
                    _nl(out)
            else:
                for wline in _wrap_preserving_words(raw_line, inner_w):
                    out.append(("", "   "))
                    out.extend(_render_inline_md(wline, "class:text"))
                    _nl(out)
    return out


def render_diff_lines(diff_text: str, width: int, max_lines: int = 24) -> Fragments:
    """Render unified diff lines with added/removed/hunk highlighting."""
    out: Fragments = []
    lines = (diff_text or "").splitlines()
    shown = lines[:max_lines]
    cap = max(20, width - 8)
    for line in shown:
        clipped = line[:cap] + ("…" if len(line) > cap else "")
        out.append(("class:tool_tree", "     │ "))
        if line.startswith("+++") or line.startswith("---"):
            out.append(("class:diff_hdr", clipped))
        elif line.startswith("@@"):
            out.append(("class:diff_hunk", clipped))
        elif line.startswith("+"):
            out.append(("class:diff_add", clipped))
        elif line.startswith("-"):
            out.append(("class:diff_del", clipped))
        else:
            out.append(("class:muted", clipped))
        _nl(out)
    if len(lines) > max_lines:
        out.append(("class:tool_tree", "     │ "))
        out.append(("class:muted", f"… ({len(lines) - max_lines} more diff lines)"))
        _nl(out)
    return out


def render_welcome_card(
    state: TUIState,
    provider_name: str,
    model_name: str,
    effort: str,
    width: int,
) -> Fragments:
    """Render a Claude Code / Antigravity inspired rounded welcome header card."""
    out: Fragments = []
    box_w = max(36, min(width - 4, 84))
    inner_w = box_w - 4

    top_title = f" Code With AI {state.version} "
    top_fill = max(1, box_w - len(top_title) - 3)
    out.append(("class:border_focus", " ╭─"))
    out.append(("class:brand", top_title))
    out.append(("class:border_focus", "─" * top_fill + "╮"))
    _nl(out)

    def row(items: Fragments, raw_len: int) -> None:
        pad = max(0, inner_w - raw_len)
        out.append(("class:border_focus", " │ "))
        out.extend(items)
        out.append(("", " " * pad))
        out.append(("class:border_focus", " │"))
        _nl(out)

    prov_disp = provider_name or "No Provider"
    model_disp = model_name or "No Model"
    folder = os.path.basename(os.path.abspath(state.root_dir)) or state.root_dir
    git_str = f" · ⎇ {state.git_branch}{'*' if state.git_dirty else ''}" if state.git_branch else ""

    if box_w >= 62:
        logo_l = "▛█▜"
        line1_text = f"Welcome to Code With AI  ·  {state.mode} mode"
        row(
            [
                ("class:brand", logo_l + "  "),
                ("class:title", line1_text[: inner_w - 5]),
            ],
            min(inner_w, len(logo_l) + 2 + len(line1_text)),
        )
        line2_plain = f"     {prov_disp} / {model_disp}"
        line2_clip = line2_plain if len(line2_plain) <= inner_w else line2_plain[: inner_w - 1] + "…"
        row(
            [
                ("class:accent_soft", "   "),
                ("class:muted", line2_clip[3:]),
            ],
            len(line2_clip),
        )
        line3_plain = f"     {folder}/{git_str}  ·  effort: {effort}"
        line3_clip = line3_plain if len(line3_plain) <= inner_w else line3_plain[: inner_w - 1] + "…"
        row([("class:muted", line3_clip)], len(line3_clip))
        row([], 0)
        tip_plain = "Tips: /help commands · Shift+Tab mode · /models switch · @file attach"
        tip_clip = tip_plain[:inner_w]
        row([("class:hint", tip_clip)], len(tip_clip))
    else:
        # Compact layout for narrow Termux screens
        t1 = f"▛█▜ {prov_disp}"[:inner_w]
        row([("class:brand", t1)], len(t1))
        t2 = f"{model_disp} ({effort})"[:inner_w]
        row([("class:muted", t2)], len(t2))
        t3 = f"{folder}/{git_str}"[:inner_w]
        row([("class:muted", t3)], len(t3))
        t4 = "/help · /models · Shift+Tab"[:inner_w]
        row([("class:hint", t4)], len(t4))

    out.append(("class:border_focus", " ╰" + "─" * (box_w - 2) + "╯"))
    _nl(out)
    return out


def render_entry(
    entry: TranscriptEntry,
    state: TUIState,
    provider_name: str,
    model_name: str,
    effort: str,
    width: int,
) -> Fragments:
    """Render a single ``TranscriptEntry`` into styled text fragments."""
    out: Fragments = []
    safe_w = max(32, width)

    if entry.kind == "welcome":
        out.extend(render_welcome_card(state, provider_name, model_name, effort, safe_w))
        _nl(out)
        return out

    if entry.kind == "user":
        content_w = max(16, safe_w - 5)
        lines = _wrap_preserving_words(entry.content, content_w)
        for line in lines:
            out.append(("class:user_bar", " ❯ "))
            out.append(("class:user_text", line))
            _nl(out)
        _nl(out)
        return out

    if entry.kind == "assistant":
        out.append(("class:ai_dot", " ● "))
        out.append(("class:tool_name", entry.title or model_name or "Assistant"))
        elapsed = entry.meta.get("elapsed")
        if elapsed is not None:
            out.append(("class:muted", f"  ({elapsed:.1f}s)"))
        _nl(out)
        out.extend(render_markdown_lines(entry.content, safe_w))
        _nl(out)
        return out

    if entry.kind == "tool":
        if entry.status == "running":
            icon_style, icon = "class:accent", state.spinner_char()
        elif entry.status == "error":
            icon_style, icon = "class:err_bold", "✗"
        else:
            icon_style, icon = "class:ok_bold", "✓"
        out.append((icon_style, f" {icon} "))
        out.append(("class:tool_name", entry.title or "Tool"))
        arg = entry.meta.get("arg", "")
        if arg:
            out.append(("class:tool_arg", f"({arg})"))
        added = entry.meta.get("added", 0)
        removed = entry.meta.get("removed", 0)
        if added or removed:
            out.append(("class:muted", "  "))
            out.append(("class:ok", f"+{added}"))
            out.append(("class:muted", " "))
            out.append(("class:err", f"−{removed}"))
        elapsed = entry.meta.get("elapsed")
        if elapsed is not None:
            out.append(("class:muted", f"  {elapsed:.2f}s"))
        _nl(out)

        diff_text = entry.meta.get("diff", "")
        if diff_text:
            max_d = 10 if state.collapsed_tools else 40
            out.extend(render_diff_lines(diff_text, safe_w, max_lines=max_d))
        elif entry.content:
            preview_lines = entry.content.strip().splitlines()
            max_l = 3 if state.collapsed_tools else 28
            for idx, ln in enumerate(preview_lines[:max_l]):
                connector = "   └ " if idx == 0 else "     "
                out.append(("class:tool_tree", connector))
                clipped = ln[: max(20, safe_w - 8)]
                out.append(("class:muted", clipped))
                _nl(out)
            if len(preview_lines) > max_l:
                out.append(("class:tool_tree", "     "))
                out.append(("class:hint", f"… ({len(preview_lines) - max_l} more lines — Ctrl+R to expand)"))
                _nl(out)
        _nl(out)
        return out

    if entry.kind == "diff":
        added, removed = compute_diff_stats(entry.content)
        out.append(("class:info", " ◈ "))
        out.append(("class:tool_name", entry.title or "Diff"))
        out.append(("class:muted", "  "))
        out.append(("class:ok", f"+{added}"))
        out.append(("class:muted", " "))
        out.append(("class:err", f"−{removed}"))
        _nl(out)
        out.extend(render_diff_lines(entry.content, safe_w, max_lines=16 if state.collapsed_tools else 60))
        _nl(out)
        return out

    if entry.kind == "shell":
        status_sty, icon = ("class:ok_bold", "✓") if entry.status != "error" else ("class:err_bold", "✗")
        out.append((status_sty, f" $ "))
        out.append(("class:tool_name", entry.title or "shell"))
        rc = entry.meta.get("returncode")
        if rc is not None:
            out.append(("class:ok" if rc == 0 else "class:err", f"  [exit {rc}]"))
        _nl(out)
        if entry.content:
            lines = entry.content.rstrip("\n").splitlines()
            max_l = 10 if state.collapsed_tools else 60
            for idx, ln in enumerate(lines[:max_l]):
                out.append(("class:tool_tree", "   │ "))
                out.append(("class:text", ln[: max(20, safe_w - 8)]))
                _nl(out)
            if len(lines) > max_l:
                out.append(("class:tool_tree", "   │ "))
                out.append(("class:hint", f"… ({len(lines) - max_l} more lines — Ctrl+R to expand)"))
                _nl(out)
        _nl(out)
        return out

    if entry.kind == "plan":
        out.append(("class:info", " ◇ "))
        out.append(("class:tool_name", entry.title or "Plan"))
        _nl(out)
        out.extend(render_markdown_lines(entry.content, safe_w))
        _nl(out)
        return out

    if entry.kind == "error":
        out.append(("class:err_bold", " ✗ "))
        out.append(("class:err_bold", entry.title or "Error"))
        _nl(out)
        for wline in _wrap_preserving_words(entry.content, max(20, safe_w - 6)):
            out.append(("class:err", "   " + wline))
            _nl(out)
        _nl(out)
        return out

    # system / default
    if entry.title:
        out.append(("class:info", " · "))
        out.append(("class:title", entry.title))
        _nl(out)
    for raw in (entry.content or "").splitlines():
        for wline in _wrap_preserving_words(raw, max(20, safe_w - 4)):
            out.append(("class:muted", "   " + wline))
            _nl(out)
    _nl(out)
    return out


def render_status_bar(
    state: TUIState,
    provider_name: str,
    model_name: str,
    effort: str,
    attached_count: int,
    used_tokens: int,
    max_tokens: int,
    session_id: str,
    width: int,
) -> Fragments:
    """Render the bottom status strip with mode pill, model, git, and context meter."""
    mode_cls = f"class:status_mode_{state.mode.lower()}"
    parts: Fragments = [
        (mode_cls, f" {state.mode} "),
        ("class:status_bg", " "),
    ]
    model_short = model_name or "no-model"
    if len(model_short) > 28 and width < 100:
        model_short = model_short[:25] + "…"
    parts.append(("class:status_key", model_short))
    parts.append(("class:status_bg", f" · {effort}"))
    if state.git_branch:
        parts.append(("class:status_muted", " · "))
        parts.append(("class:status_ok" if not state.git_dirty else "class:status_warn", f"⎇ {state.git_branch}{'*' if state.git_dirty else ''}"))
    if attached_count:
        parts.append(("class:status_bg", f" · {attached_count}f"))
    if state.auto_approve:
        parts.append(("class:status_warn", " · auto"))

    filled, empty, ratio = format_context_meter(used_tokens, max_tokens, width=8 if width >= 72 else 5)
    meter_cls = "class:status_err" if ratio >= 0.9 else ("class:status_warn" if ratio >= 0.75 else "class:meter_fill")
    pct = int(round(ratio * 100))

    right_parts: Fragments = []
    if width >= 58:
        right_parts.extend([
            (meter_cls, filled),
            ("class:meter_empty", empty),
            ("class:status_bg", f" {pct}% {format_token_count(used_tokens)}/{format_token_count(max_tokens)}"),
        ])
    if session_id and width >= 96:
        right_parts.append(("class:status_muted", f" · {session_id[-6:]}"))
    right_parts.append(("class:status_bg", " "))

    left_len = sum(len(t) for _, t in parts)
    right_len = sum(len(t) for _, t in right_parts)
    gap = max(1, width - left_len - right_len)
    parts.append(("class:status_bg", " " * gap))
    parts.extend(right_parts)
    return parts


def render_keybinds_bar(state: TUIState, width: int) -> Fragments:
    """Render compact muted keybinding hints below the status bar."""
    if state.pending_exit_ts and (time.time() - state.pending_exit_ts) <= 3.0:
        return [("class:warn_bold", " Press Ctrl+C again within 3s to exit")]
    if state.scroll_offset > 0:
        return [
            ("class:warn", f" ↑ Scrolled up {state.scroll_offset}L"),
            ("class:hint", " · "),
            ("class:hint_key", "End"),
            ("class:hint", " jump to latest · "),
            ("class:hint_key", "PgUp/PgDn"),
            ("class:hint", " scroll"),
        ]
    if width < 68:
        hints = [("Shift+Tab", "mode"), ("Ctrl+P", "cmd"), ("Ctrl+G", "model"), ("Ctrl+C×2", "exit")]
    elif width < 118:
        hints = [
            ("Shift+Tab", "mode"),
            ("Ctrl+P", "cmd"),
            ("Ctrl+G", "model"),
            ("Ctrl+O", "files"),
            ("Ctrl+C×2", "exit"),
        ]
    else:
        hints = [
            ("Shift+Tab", "mode"),
            ("Ctrl+P", "palette"),
            ("Ctrl+G", "models"),
            ("Ctrl+E", "effort"),
            ("Ctrl+O", "files"),
            ("Ctrl+R", "expand"),
            ("Ctrl+L", "clear"),
            ("Ctrl+C×2", "exit"),
        ]
    out: Fragments = [("class:hint", " ")]
    for i, (k, desc) in enumerate(hints):
        if i:
            out.append(("class:hint", " · "))
        out.append(("class:hint_key", k))
        out.append(("class:hint", f" {desc}"))
    return out


# ═══════════════════════════════════════════════════════════════════════════════
# Interactive prompt_toolkit Application
# ═══════════════════════════════════════════════════════════════════════════════


class CodingTUI:
    """Full-screen Claude Code / Antigravity style TUI backed by ``code_with_ai``."""

    def __init__(
        self,
        session: Dict[str, Any],
        prompts: Optional[Dict[str, str]] = None,
        cwai_module: Any = None,
        root_dir: Optional[str] = None,
    ):
        if not HAS_PROMPT_TOOLKIT:
            raise RuntimeError("prompt_toolkit is required to launch the TUI.")

        self.session = session
        self.prompts = prompts if prompts is not None else {}
        self.cwai = cwai_module
        self.root_dir = os.path.abspath(root_dir or os.getcwd())

        branch, dirty = detect_git_info(self.root_dir)
        self.state = TUIState(
            root_dir=self.root_dir,
            version=read_app_version(self.root_dir),
            theme=str(session.get("tui_theme", "claude")) if session.get("tui_theme") in THEMES else "claude",
            git_branch=branch,
            git_dirty=dirty,
            file_browser_dir=self.root_dir,
            workspace_files=collect_workspace_files(self.root_dir),
        )
        self.commands = self._load_commands()
        self.state.add_entry("welcome")
        self._seed_diagnostics()

        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self.input_buffer = Buffer(multiline=True, accept_handler=None)
        self.input_buffer.on_text_changed += self._on_input_changed
        self.overlay_input = Buffer(multiline=False)
        self.overlay_input.on_text_changed += self._on_overlay_filter_changed

        self._current_suggestions: List[Tuple[str, str, str]] = []  # (kind, value, desc)
        self._last_transcript_lines: List[Fragments] = []
        self.app: Optional[Application] = None

    # ── Metadata helpers ────────────────────────────────────────────────────

    def _get_term_size(self) -> Tuple[int, int]:
        try:
            sz = shutil.get_terminal_size((80, 24))
            return max(40, sz.columns), max(12, sz.lines)
        except OSError:
            return 80, 24

    def _get_provider_name(self) -> str:
        prov = self.session.get("provider")
        if isinstance(prov, dict):
            return prov.get("name") or self.session.get("provider_key") or "No Provider"
        return self.session.get("provider_key") or "No Provider"

    def _get_model_name(self) -> str:
        return self.session.get("model") or "No Model"

    def _get_attached_files(self) -> Dict[str, Any]:
        if self.cwai is not None and hasattr(self.cwai, "attached_files"):
            return self.cwai.attached_files
        return self.session.setdefault("_tui_attached_files", {})

    def _load_commands(self) -> List[Tuple[str, str]]:
        seen: Dict[str, str] = {}
        for cmd, desc in DEFAULT_SLASH_COMMANDS:
            seen[cmd] = desc
        if self.cwai is not None and hasattr(self.cwai, "_init_commands"):
            try:
                for k, v in self.cwai._init_commands().items():
                    if k.startswith("/") and k not in seen:
                        seen[k] = v
            except Exception:
                pass
        try:
            from command_system.core.command_registry import CommandRegistry

            for name, meta in CommandRegistry(self.root_dir).meta.items():
                seen.setdefault(name, meta.description)
        except Exception:
            pass
        return sorted(seen.items(), key=lambda kv: kv[0])

    def _seed_diagnostics(self) -> None:
        try:
            from startup_checks import StartupDiagnostics

            items = StartupDiagnostics(self.root_dir, offline=True).run()
            parts = [f"{'✓' if d.ok else '!'} {d.name}: {d.detail}" for d in items]
            self.state.add_entry("system", title="Startup checks", content="  |  ".join(parts))
        except Exception:
            pass

    def _refresh_git(self) -> None:
        self.state.git_branch, self.state.git_dirty = detect_git_info(self.root_dir)

    def _invalidate(self) -> None:
        if self.app is not None:
            try:
                self.app.invalidate()
            except Exception:
                pass

    def _save_session_snapshot(self) -> None:
        sm = self.session.get("_session_mgr")
        so = self.session.get("_session_obj")
        if sm and so:
            try:
                so.active_model = self.session.get("model") or ""
                so.provider = self.session.get("provider_key") or ""
                so.reasoning_effort = self.session.get("reasoning_effort", "medium")
                so.context_window = int(self.session.get("context_window", 32768))
                so.conversation = list(self.session.get("history", []))
                sm.save(so)
            except Exception:
                pass

    # ── Suggestions (/commands & @files) ────────────────────────────────────

    def _update_suggestions(self) -> None:
        text = self.input_buffer.text
        cursor_text = text[: self.input_buffer.cursor_position]
        items: List[Tuple[str, str, str]] = []
        if text.startswith("/") and "\n" not in text and " " not in text:
            for cmd, desc in filter_slash_commands(text, self.commands, limit=8):
                items.append(("cmd", cmd, desc))
        else:
            at_q = extract_at_token(cursor_text)
            if at_q is not None:
                for rel in filter_file_suggestions(at_q, self.state.workspace_files, limit=8):
                    items.append(("file", rel, "attach context"))
        self._current_suggestions = items
        if self.state.suggest_index >= len(items):
            self.state.suggest_index = 0

    def _on_input_changed(self, _buf: Buffer) -> None:
        self._update_suggestions()
        self._invalidate()

    def _accept_suggestion(self) -> bool:
        if not self._current_suggestions:
            return False
        kind, value, _ = self._current_suggestions[self.state.suggest_index % len(self._current_suggestions)]
        if kind == "cmd":
            self.input_buffer.text = value + (" " if value in ("/agent", "/attach", "/edit", "/new", "/run", "/debug", "/explain", "/symbols", "/effort", "/context", "/theme", "/mode", "/git", "/search") else "")
            self.input_buffer.cursor_position = len(self.input_buffer.text)
            self._current_suggestions = []
            return True
        if kind == "file":
            text = self.input_buffer.text
            cur = self.input_buffer.cursor_position
            before = text[:cur]
            after = text[cur:]
            m = re.search(r"@([^\s@]*)$", before)
            if m:
                new_before = before[: m.start()] + f"@{value} "
                self.input_buffer.text = new_before + after
                self.input_buffer.cursor_position = len(new_before)
                self._attach_file(value, announce=False)
            self._current_suggestions = []
            return True
        return False

    # ── Context file attach / detach ────────────────────────────────────────

    def _attach_file(self, path: str, announce: bool = True) -> bool:
        full = os.path.abspath(os.path.join(self.root_dir, path))
        if not os.path.isfile(full):
            if announce:
                self.state.add_entry("error", title="Attach failed", content=f"File not found: {path}")
            return False
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError as exc:
            if announce:
                self.state.add_entry("error", title="Attach failed", content=str(exc))
            return False
        lang = "text"
        if self.cwai is not None and hasattr(self.cwai, "detect_lang"):
            try:
                lang = self.cwai.detect_lang(full)
            except Exception:
                pass
        attached = self._get_attached_files()
        attached[full] = {"lang": lang, "content": content}
        rel = os.path.relpath(full, self.root_dir)
        if announce:
            self.state.add_entry("system", title="Attached context", content=f"{rel} ({len(content)} chars, {lang})")
        return True

    def _detach_file(self, arg: str) -> None:
        attached = self._get_attached_files()
        if not arg or arg.lower() == "all":
            n = len(attached)
            attached.clear()
            self.state.add_entry("system", title="Detached context", content=f"Removed {n} attached file(s).")
            return
        target = os.path.abspath(os.path.join(self.root_dir, arg))
        removed = False
        for k in list(attached.keys()):
            if k == target or os.path.relpath(k, self.root_dir) == arg or os.path.basename(k) == arg:
                del attached[k]
                removed = True
        msg = f"Detached {arg}." if removed else f"Not attached: {arg}"
        self.state.add_entry("system", title="Context", content=msg)

    # ── Approval modal bridge (called from background agent thread) ─────────

    def request_approval(self, title: str, detail: str = "", diff: str = "") -> bool:
        if self.state.auto_approve:
            return True
        req = ApprovalRequest(title=title, detail=detail, diff=diff)
        with self._lock:
            self.state.approval = req
            self.state.overlay = "approval"
            self.state.overlay_index = 0
        self._invalidate()
        req.event.wait()
        if req.decision == "always":
            self.state.auto_approve = True
            return True
        return req.decision == "allow"

    def _resolve_approval(self, decision: str) -> None:
        req = self.state.approval
        if req is not None:
            req.decision = decision
            req.event.set()
        self.state.approval = None
        if self.state.overlay == "approval":
            self.state.overlay = None
        self._invalidate()

    # ── Overlays / Modals ───────────────────────────────────────────────────

    def _open_overlay(self, name: str) -> None:
        self.state.overlay = name
        self.state.overlay_index = 0
        self.state.overlay_filter = ""
        self.overlay_input.text = ""
        self._rebuild_overlay_items()
        if self.app is not None and name in ("palette", "models", "files"):
            try:
                self.app.layout.focus(self.overlay_input)
            except Exception:
                pass
        self._invalidate()

    def _close_overlay(self) -> None:
        if self.state.overlay == "approval":
            self._resolve_approval("deny")
            return
        self.state.overlay = None
        self.state.overlay_filter = ""
        self.state.overlay_items = []
        if self.app is not None:
            try:
                self.app.layout.focus(self.input_buffer)
            except Exception:
                pass
        self._invalidate()

    def _on_overlay_filter_changed(self, buf: Buffer) -> None:
        self.state.overlay_filter = buf.text
        self.state.overlay_index = 0
        self._rebuild_overlay_items()
        self._invalidate()

    def _rebuild_overlay_items(self) -> None:
        name = self.state.overlay
        flt = self.state.overlay_filter.strip().lower()
        items: List[Dict[str, Any]] = []

        if name == "palette":
            for cmd, desc in self.commands:
                if not flt or flt in cmd.lower() or flt in desc.lower():
                    items.append({"label": cmd, "meta": desc, "value": cmd})
        elif name == "models":
            providers = getattr(self.cwai, "PROVIDERS", {}) if self.cwai else {}
            order = getattr(self.cwai, "PROVIDER_ORDER", list(providers.keys())) if self.cwai else []
            active_pk = self.session.get("provider_key")
            for pk in order:
                p = providers.get(pk)
                if not p:
                    continue
                env_var = p.get("env_var", "")
                ready = bool(p.get("free") or (env_var and os.environ.get(env_var, "").strip()) or (pk == active_pk and (self.session.get("api_key") or "").strip()))
                badge = "ready" if ready else f"needs {env_var}"
                for mname in p.get("models") or [p.get("default_model", "")]:
                    if not mname:
                        continue
                    is_active = pk == active_pk and mname == self.session.get("model")
                    lbl = f"{p['name']} · {mname}"
                    if flt and flt not in lbl.lower() and flt not in pk.lower():
                        continue
                    items.append({
                        "label": lbl,
                        "meta": f"{'*ACTIVE* ' if is_active else ''}[{badge}]",
                        "provider_key": pk,
                        "model": mname,
                        "ready": ready,
                        "active": is_active,
                    })
        elif name == "effort":
            cur = self.session.get("reasoning_effort", "medium")
            for lvl in EFFORT_LEVELS:
                items.append({
                    "label": lvl,
                    "meta": "*ACTIVE*" if lvl == cur else "reasoning budget",
                    "value": lvl,
                    "active": lvl == cur,
                })
        elif name == "sessions":
            try:
                from session_manager import SessionManager

                for s in SessionManager().list_sessions()[:30]:
                    items.append({
                        "label": s.session_id,
                        "meta": f"{s.provider or '?'}/{s.active_model or '?'} · {len(s.conversation)} msgs",
                        "session": s,
                    })
            except Exception as exc:
                items.append({"label": "(error)", "meta": str(exc)})
        elif name == "files":
            cur_dir = self.state.file_browser_dir
            attached = self._get_attached_files()
            try:
                raw_entries = sorted(os.listdir(cur_dir))
            except OSError:
                raw_entries = []
            dirs = [e for e in raw_entries if os.path.isdir(os.path.join(cur_dir, e)) and e not in IGNORED_DIRS]
            files = [e for e in raw_entries if os.path.isfile(os.path.join(cur_dir, e))]
            candidates = [".."] + [f"{d}/" for d in dirs] + files
            for entry in candidates:
                if flt and flt not in entry.lower():
                    continue
                full = os.path.normpath(os.path.join(cur_dir, entry.rstrip("/")))
                is_dir = entry == ".." or entry.endswith("/")
                is_att = (not is_dir) and (full in attached)
                items.append({
                    "label": ("📁 " if is_dir else ("✓ " if is_att else "📄 ")) + entry,
                    "meta": "dir" if is_dir else ("attached" if is_att else "Enter to attach"),
                    "path": full,
                    "is_dir": is_dir,
                    "attached": is_att,
                })
        self.state.overlay_items = items

    def _activate_overlay_item(self) -> None:
        items = self.state.overlay_items
        if not items:
            self._close_overlay()
            return
        item = items[self.state.overlay_index % len(items)]
        ov = self.state.overlay

        if ov == "palette":
            cmd = item["value"]
            self._close_overlay()
            if cmd in ("/models", "/effort", "/files", "/help", "/sessions"):
                self._handle_submission(cmd)
            else:
                self.input_buffer.text = cmd + (" " if cmd in ("/agent", "/attach", "/edit", "/new", "/run", "/debug", "/explain", "/symbols", "/context", "/theme", "/mode", "/git", "/search") else "")
                self.input_buffer.cursor_position = len(self.input_buffer.text)
            return

        if ov == "models":
            pk = item.get("provider_key")
            model = item.get("model")
            if pk and self.cwai is not None and pk in self.cwai.PROVIDERS:
                prov = self.cwai.PROVIDERS[pk]
                env_var = prov.get("env_var", "")
                key = os.environ.get(env_var, "").strip() if env_var else ""
                if not key and prov.get("free"):
                    key = "anonymous"
                if not key and self.session.get("provider_key") == pk:
                    key = (self.session.get("api_key") or "").strip()
                if not key and hasattr(self.cwai, "get_saved_provider_key"):
                    try:
                        saved, _ = self.cwai.get_saved_provider_key(pk)
                        if saved:
                            key = (self.cwai.decrypt_api_key(saved) or "").strip()
                    except Exception:
                        pass
                self.session["provider_key"] = pk
                self.session["provider"] = prov
                self.session["model"] = model
                # Always overwrite api_key so another provider's key is never leaked across switches
                self.session["api_key"] = key
                self._save_session_snapshot()
                note = f"Switched to {prov['name']} / {model}"
                if not key:
                    note += f" (set {env_var} or run /key <api_key>)"
                self.state.add_entry("system", title="Model updated", content=note)
            self._close_overlay()
            return

        if ov == "effort":
            lvl = item.get("value", "medium")
            self.session["reasoning_effort"] = lvl
            reg = self.session.get("_cmd_registry")
            if reg is not None:
                reg.current_effort = lvl
            self._save_session_snapshot()
            self.state.add_entry("system", title="Reasoning effort", content=f"Set to {lvl}")
            self._close_overlay()
            return

        if ov == "sessions":
            s = item.get("session")
            if s is not None:
                self.session["session_id"] = s.session_id
                self.session["model"] = s.active_model or self.session.get("model")
                self.session["reasoning_effort"] = s.reasoning_effort
                self.session["context_window"] = s.context_window
                self.session["history"] = list(s.conversation)
                if s.provider and self.cwai is not None and s.provider in self.cwai.PROVIDERS:
                    self.session["provider_key"] = s.provider
                    self.session["provider"] = self.cwai.PROVIDERS[s.provider]
                self.state.add_entry("system", title="Resumed session", content=f"{s.session_id} ({len(s.conversation)} messages)")
            self._close_overlay()
            return

        if ov == "files":
            if item.get("is_dir"):
                self.state.file_browser_dir = item["path"]
                self.state.overlay_index = 0
                self.overlay_input.text = ""
                self._rebuild_overlay_items()
                self._invalidate()
            else:
                path = item["path"]
                attached = self._get_attached_files()
                if path in attached:
                    del attached[path]
                else:
                    self._attach_file(path, announce=False)
                self._rebuild_overlay_items()
                self._invalidate()
            return

        self._close_overlay()

    # ── Command & Submission Handling ───────────────────────────────────────

    def _handle_submission(self, raw_text: str) -> None:
        text = raw_text.strip()
        if not text:
            return
        self.state.push_history(text)
        self.state.auto_scroll = True
        self.state.scroll_offset = 0

        if self.state.busy:
            self.state.add_entry("system", title="Busy", content="A task is already running. Press Esc to cancel it.")
            self._invalidate()
            return

        # Direct exit / classic return
        low = text.lower()
        if low in ("/exit", "/quit", "exit", "quit"):
            self.state.exit_reason = "exit"
            if self.app:
                self.app.exit(result="exit")
            return
        if low == "/classic":
            self.state.exit_reason = "classic"
            if self.app:
                self.app.exit(result="classic")
            return

        # Shell passthrough with '!' or SHELL mode
        if text.startswith("!") or (self.state.mode == "SHELL" and not text.startswith("/")):
            cmd = text[1:].strip() if text.startswith("!") else text
            self._run_in_thread(f"Running {cmd[:32]}", self._exec_shell, cmd)
            return

        # Slash commands
        if text.startswith("/"):
            parts = text.split(None, 1)
            head = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if head == "/help":
                self._open_overlay("help")
                return
            if head == "/models":
                if self.cwai is not None and hasattr(self.cwai, "sync_models_from_config"):
                    try:
                        self.cwai.sync_models_from_config(self.root_dir)
                    except Exception:
                        pass
                self._open_overlay("models")
                return
            if head == "/files":
                self._open_overlay("files")
                return
            if head == "/sessions":
                self._open_overlay("sessions")
                return
            if head == "/expand":
                self.state.collapsed_tools = not self.state.collapsed_tools
                state_txt = "collapsed" if self.state.collapsed_tools else "expanded"
                self.state.add_entry("system", title="Tool details", content=f"Now {state_txt}.")
                return
            if head == "/clear":
                self.state.entries.clear()
                self.session.setdefault("history", []).clear()
                self.state.add_entry("welcome")
                self._save_session_snapshot()
                return
            if head == "/theme":
                if not arg:
                    self.state.add_entry("system", title="Theme", content=f"Active: {self.state.theme} | Available: {', '.join(THEMES.keys())}")
                elif self.state.set_theme(arg):
                    self.session["tui_theme"] = self.state.theme
                    if self.app:
                        self.app.style = self._build_style()
                    self.state.add_entry("system", title="Theme updated", content=f"Switched to {self.state.theme}")
                else:
                    self.state.add_entry("error", title="Unknown theme", content=f"Choose from: {', '.join(THEMES.keys())}")
                return
            if head == "/mode":
                if not arg:
                    self.state.cycle_mode()
                elif arg.upper() in MODES:
                    self.state.mode = arg.upper()
                else:
                    self.state.add_entry("error", title="Unknown mode", content=f"Choose from: {', '.join(MODES)}")
                    return
                self.state.add_entry("system", title="Mode", content=f"{self.state.mode} — {MODE_DESCRIPTIONS[self.state.mode]}")
                return
            if head == "/effort":
                if not arg:
                    self._open_overlay("effort")
                    return
                if arg.lower() in EFFORT_LEVELS:
                    self.session["reasoning_effort"] = arg.lower()
                    reg = self.session.get("_cmd_registry")
                    if reg is not None:
                        reg.current_effort = arg.lower()
                    self._save_session_snapshot()
                    self.state.add_entry("system", title="Reasoning effort", content=f"Set to {arg.lower()}")
                else:
                    self.state.add_entry("error", title="Invalid effort", content=f"Choose from: {', '.join(EFFORT_LEVELS)}")
                return
            if head == "/attach":
                if not arg:
                    self._open_overlay("files")
                else:
                    self._attach_file(arg)
                return
            if head == "/detach":
                self._detach_file(arg or "all")
                return
            if head == "/status":
                self._show_status_card()
                return
            if head in ("/provider", "/model"):
                if self.cwai is not None and hasattr(self.cwai, "sync_models_from_config"):
                    try:
                        self.cwai.sync_models_from_config(self.root_dir)
                    except Exception:
                        pass
                self._open_overlay("models")
                return
            if head == "/key":
                clean_key = arg.strip()
                if not clean_key:
                    self.state.add_entry(
                        "system",
                        title="Usage",
                        content="Run /key <api_key> or set the provider env var (e.g. export NVIDIA_API_KEY=...).",
                    )
                    return
                self.session["api_key"] = clean_key
                pk = self.session.get("provider_key")
                if pk and self.cwai is not None and hasattr(self.cwai, "save_provider_key"):
                    try:
                        self.cwai.save_provider_key(pk, clean_key, self.session.get("model"))
                    except Exception:
                        pass
                self.state.add_entry("system", title="API key updated", content=f"Key: {mask_api_key(clean_key)}")
                return
            if head == "/agent":
                if not arg:
                    self.state.add_entry("system", title="Usage", content="/agent <task description>")
                    return
                self.state.add_entry("user", content=text)
                self._run_in_thread("Agent working", self._exec_agent, arg)
                return
            if head == "/retry":
                last = self.session.get("last_user_message", "")
                if not last:
                    self.state.add_entry("system", title="Retry", content="No previous user message to retry.")
                    return
                self._run_in_thread("Retrying", self._exec_chat, last)
                return

            # Delegate other slash commands to code_with_ai.dispatch_command
            self.state.add_entry("user", content=text)
            self._run_in_thread(f"Running {head}", self._exec_legacy_command, text)
            return

        # Auto-attach any @file mentions present in the prompt
        for m in re.finditer(r"(?:^|\s)@([^\s@]+)", text):
            candidate = m.group(1)
            if os.path.isfile(os.path.join(self.root_dir, candidate)):
                self._attach_file(candidate, announce=False)

        self.state.add_entry("user", content=text)
        self.session["last_user_message"] = text

        if self.state.mode == "AGENT":
            self._run_in_thread("Agent working", self._exec_agent, text)
        elif self.state.mode == "PLAN":
            plan_prompt = (
                "Create a concise, numbered, step-by-step implementation plan (do NOT output edits yet) for:\n"
                + text
            )
            self._run_in_thread("Planning", self._exec_chat, plan_prompt, True)
        else:
            self._run_in_thread("Thinking", self._exec_chat, text, False)

    def _show_status_card(self) -> None:
        attached = self._get_attached_files()
        used, limit, _ = compute_context_usage(
            self.session.get("history", []),
            attached,
            int(self.session.get("context_window", 32768)),
        )
        lines = [
            f"Provider : {self._get_provider_name()}",
            f"Model    : {self._get_model_name()}",
            f"API Key  : {mask_api_key(str(self.session.get('api_key') or ''))}",
            f"Session  : {self.session.get('session_id') or '(unsaved)'}",
            f"Mode     : {self.state.mode}  |  Theme: {self.state.theme}",
            f"Effort   : {self.session.get('reasoning_effort', 'medium')}",
            f"Context  : {format_token_count(used)} / {format_token_count(limit)} tokens",
            f"Attached : {len(attached)} file(s)",
            f"History  : {len(self.session.get('history', []))} message(s)",
            f"Git      : {self.state.git_branch or 'n/a'}{'*' if self.state.git_dirty else ''}",
        ]
        self.state.add_entry("system", title="Session Status", content="\n".join(lines))

    # ── Background Workers ──────────────────────────────────────────────────

    def _run_in_thread(self, label: str, fn: Callable[..., None], *args: Any) -> None:
        self._cancel_event.clear()
        self.state.busy = True
        self.state.busy_label = label
        self.state.busy_started = time.time()
        self._invalidate()

        def runner() -> None:
            try:
                fn(*args)
            except Exception as exc:
                self.state.add_entry("error", title="Execution error", content=str(exc))
            finally:
                self.state.busy = False
                self.state.busy_label = ""
                self._refresh_git()
                self._save_session_snapshot()
                self._invalidate()

        t = threading.Thread(target=runner, daemon=True)
        t.start()

    def _exec_shell(self, cmd: str) -> None:
        if not cmd:
            return
        t0 = time.time()
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=self.root_dir,
                capture_output=True,
                text=True,
                timeout=120,
            )
            combined = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
            self.state.add_entry(
                "shell",
                title=cmd,
                content=combined.strip() or "(no output)",
                status="done" if proc.returncode == 0 else "error",
                meta={"returncode": proc.returncode, "elapsed": time.time() - t0},
            )
            self.state.workspace_files = collect_workspace_files(self.root_dir)
        except subprocess.TimeoutExpired:
            self.state.add_entry("error", title="Command timeout", content=cmd)

    def _exec_chat(self, prompt_text: str, is_plan: bool = False) -> None:
        if self.cwai is None:
            self.state.add_entry("error", title="Unavailable", content="cwai backend module is not attached.")
            return
        prov = self.session.get("provider")
        mod = self.session.get("model")
        key = self.session.get("api_key")
        if not prov or not mod:
            self.state.add_entry(
                "error",
                title="No provider/model",
                content="Press Ctrl+G or run /models to pick a provider & model.",
            )
            return
        t0 = time.time()
        hist = self.session.setdefault("history", [])
        reply = self.cwai.send_message(
            prov,
            mod,
            key or "",
            hist,
            prompt_text,
            silent=True,
            include_context=True,
            spinner=False,
        )
        elapsed = time.time() - t0
        if reply is None:
            self.state.add_entry(
                "error",
                title="Request failed",
                content="Check your API key, network connection, or selected model (/models).",
            )
            return
        self.cwai.last_reply = reply
        self.state.add_entry(
            "plan" if is_plan else "assistant",
            title=("Plan" if is_plan else mod),
            content=reply,
            meta={"elapsed": elapsed},
        )

    def _exec_agent(self, task_desc: str) -> None:
        prov = self.session.get("provider")
        mod = self.session.get("model")
        key = (self.session.get("api_key") or "").strip()
        if not prov or not mod:
            self.state.add_entry(
                "error",
                title="No provider/model",
                content="Press Ctrl+G or run /models first before running the agent.",
            )
            return

        from agent_providers import ProviderConfig, ProviderManager
        from agents.core.execution_loop import HarnessExecutionLoop
        from permission_manager.core.permission_registry import PermissionManager

        ep = prov["endpoint"]
        base = ep[: -len("/chat/completions")] if ep.endswith("/chat/completions") else ep
        pm = ProviderManager([ProviderConfig(name=prov["name"], base_url=base, api_key=key, model=mod)])

        active_tool_cards: Dict[str, TranscriptEntry] = {}
        tool_timers: Dict[str, float] = {}
        pending_file_snapshots: Dict[str, str] = {}

        def on_approval(message: str) -> bool:
            return self.request_approval(title="Permission Required", detail=message)

        perms = PermissionManager(approval_cb=on_approval)

        def on_event(ev: Dict[str, Any]) -> None:
            etype = ev.get("type")
            if etype == "thinking":
                it = ev.get("iteration", 1)
                mx = ev.get("max_iterations", 1)
                self.state.busy_label = f"Agent step {it}/{mx}"
                self._invalidate()
            elif etype == "tool_start":
                act = ev.get("action", "tool")
                args = ev.get("arguments") or {}
                arg_str = args.get("path") or args.get("command") or ""
                if act == "write_file" and arg_str:
                    try:
                        full_p = os.path.realpath(os.path.join(self.root_dir, arg_str))
                        if os.path.commonpath([self.root_dir, full_p]) == self.root_dir and os.path.isfile(full_p):
                            with open(full_p, "r", encoding="utf-8", errors="replace") as f:
                                pending_file_snapshots[arg_str] = f.read()
                        else:
                            pending_file_snapshots[arg_str] = ""
                    except Exception:
                        pending_file_snapshots[arg_str] = ""
                card = self.state.add_entry(
                    "tool",
                    title=act.replace("_", " ").title(),
                    content=ev.get("reason", ""),
                    status="running",
                    meta={"arg": arg_str},
                )
                active_tool_cards[act] = card
                tool_timers[act] = time.time()
                self._invalidate()
            elif etype == "tool_done":
                act = ev.get("action", "tool")
                args = ev.get("arguments") or {}
                arg_str = args.get("path") or args.get("command") or ""
                ok_flag = bool(ev.get("ok", True))
                output = str(ev.get("output", ""))
                card = active_tool_cards.pop(act, None)
                elapsed = time.time() - tool_timers.pop(act, time.time())
                meta: Dict[str, Any] = {"arg": arg_str, "elapsed": elapsed}
                if act == "write_file" and ok_flag and arg_str in pending_file_snapshots:
                    old_txt = pending_file_snapshots.pop(arg_str)
                    new_txt = str(args.get("content", ""))
                    diff_txt = make_unified_diff(old_txt, new_txt, arg_str)
                    if diff_txt:
                        added, removed = compute_diff_stats(diff_txt)
                        meta["diff"] = diff_txt
                        meta["added"] = added
                        meta["removed"] = removed
                if card is None:
                    card = self.state.add_entry(
                        "tool",
                        title=act.replace("_", " ").title(),
                        content=output,
                        status="done" if ok_flag else "error",
                        meta=meta,
                    )
                else:
                    card.status = "done" if ok_flag else "error"
                    card.content = output
                    card.meta.update(meta)
                self._invalidate()
            elif etype == "done":
                passed = bool(ev.get("passed"))
                reason = str(ev.get("reason", ""))
                self.state.add_entry(
                    "assistant" if passed else "error",
                    title="Agent Completed" if passed else f"Agent {ev.get('status', 'Stopped')}",
                    content=reason,
                )
                self._invalidate()

        loop = HarnessExecutionLoop(self.root_dir, pm, permissions=perms, event_cb=on_event)
        loop.run(f"tui_{int(time.time())}", task_desc)
        self.state.workspace_files = collect_workspace_files(self.root_dir)

    def _exec_legacy_command(self, raw_cmd: str) -> None:
        if self.cwai is None:
            return
        import io
        import contextlib

        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                self.cwai.dispatch_command(raw_cmd, self.session, self.prompts, via_telegram=False)
        except Exception as exc:
            self.state.add_entry("error", title=f"Command failed: {raw_cmd}", content=str(exc))
            return
        out = strip_ansi(buf.getvalue()).strip()
        if out:
            self.state.add_entry("system", title=raw_cmd, content=out)
        self.state.workspace_files = collect_workspace_files(self.root_dir)

    # ── Layout Builders ─────────────────────────────────────────────────────

    def _build_style(self) -> Style:
        theme = THEMES.get(self.state.theme, THEMES["claude"])
        return Style.from_dict(theme)

    def _render_transcript_fragments(self) -> Fragments:
        width, height = self._get_term_size()
        prov = self._get_provider_name()
        mod = self._get_model_name()
        effort = str(self.session.get("reasoning_effort", "medium"))

        all_frags: Fragments = []
        for entry in list(self.state.entries):
            all_frags.extend(render_entry(entry, self.state, prov, mod, effort, width))

        # Split fragments into visual lines so scrolling is exact and rock-solid
        lines: List[Fragments] = []
        cur: Fragments = []
        for sty, txt in all_frags:
            parts = txt.split("\n")
            for i, part in enumerate(parts):
                if part:
                    cur.append((sty, part))
                if i < len(parts) - 1:
                    lines.append(cur)
                    cur = []
        if cur:
            lines.append(cur)

        # Estimate visible transcript rows (minus composer, status, hints, suggestions)
        chrome = 7 + (1 if self.state.busy else 0) + (min(8, len(self._current_suggestions)) + 1 if self._current_suggestions else 0)
        visible = max(4, height - chrome)
        max_scroll = max(0, len(lines) - visible)
        if self.state.auto_scroll:
            self.state.scroll_offset = 0
        else:
            self.state.scroll_offset = max(0, min(self.state.scroll_offset, max_scroll))

        end_idx = len(lines) - self.state.scroll_offset
        start_idx = max(0, end_idx - visible)
        slice_lines = lines[start_idx:end_idx]

        out: Fragments = []
        for ln in slice_lines:
            out.extend(ln)
            out.append(("", "\n"))
        return out

    def _render_thinking_bar(self) -> Fragments:
        if not self.state.busy:
            return []
        elapsed = max(0.0, time.time() - self.state.busy_started)
        return [
            ("class:thinking", f" {self.state.spinner_char()} "),
            ("class:thinking_text", f"{self.state.busy_label}… "),
            ("class:muted", f"({elapsed:.1f}s · Esc to interrupt)"),
        ]

    def _render_suggestions(self) -> Fragments:
        items = self._current_suggestions
        if not items:
            return []
        width, _ = self._get_term_size()
        out: Fragments = []
        box_w = max(32, width - 4)
        for i, (kind, value, desc) in enumerate(items):
            sel = i == (self.state.suggest_index % len(items))
            prefix = " ❯ " if sel else "   "
            tag = value if kind == "cmd" else f"@{value}"
            left = f"{prefix}{tag:<20}"
            avail = max(8, box_w - len(left) - 2)
            right = (desc[: avail - 1] + "…") if len(desc) > avail else desc
            pad = max(0, box_w - len(left) - len(right))
            if sel:
                out.append(("class:suggest_sel", left + right + " " * pad))
            else:
                out.append(("class:suggest_cmd", f"{prefix}{tag:<20}"))
                out.append(("class:suggest_desc", right))
                out.append(("class:suggest_bg", " " * pad))
            out.append(("", "\n"))
        return out

    def _render_composer_top(self) -> Fragments:
        width, _ = self._get_term_size()
        label = f" {self.state.mode} "
        fill = max(1, width - len(label) - 5)
        return [
            ("class:border_focus", " ╭─"),
            ("class:brand", label),
            ("class:border_focus", "─" * fill + "╮"),
        ]

    def _render_composer_bottom(self) -> Fragments:
        width, _ = self._get_term_size()
        placeholder = " Enter send · Alt+Enter newline · / commands · @ file · ! shell "
        if width < 72:
            placeholder = " Enter send · / cmd · @ file "
        fill = max(1, width - len(placeholder) - 4)
        return [
            ("class:border_focus", " ╰" + "─" * fill),
            ("class:hint", placeholder),
            ("class:border_focus", "╯"),
        ]

    def _render_status(self) -> Fragments:
        width, _ = self._get_term_size()
        attached = self._get_attached_files()
        used, limit, _ = compute_context_usage(
            self.session.get("history", []),
            attached,
            int(self.session.get("context_window", 32768)),
        )
        return render_status_bar(
            self.state,
            self._get_provider_name(),
            self._get_model_name(),
            str(self.session.get("reasoning_effort", "medium")),
            len(attached),
            used,
            limit,
            str(self.session.get("session_id") or ""),
            width,
        )

    def _render_keybinds(self) -> Fragments:
        width, _ = self._get_term_size()
        return render_keybinds_bar(self.state, width)

    def _render_modal(self) -> Fragments:
        ov = self.state.overlay
        if not ov:
            return []
        width, height = self._get_term_size()
        modal_w = max(38, min(width - 6, 82))
        inner_w = modal_w - 4
        out: Fragments = []

        def top(title: str) -> None:
            t = f" {title} "
            fill = max(1, modal_w - len(t) - 3)
            out.append(("class:border_modal", "╭─"))
            out.append(("class:modal_title", t))
            out.append(("class:border_modal", "─" * fill + "╮"))
            _nl(out)

        def row(frags: Fragments, raw_len: int) -> None:
            pad = max(0, inner_w - raw_len)
            out.append(("class:border_modal", "│ "))
            out.extend(frags)
            out.append(("class:modal_bg", " " * pad))
            out.append(("class:border_modal", " │"))
            _nl(out)

        def bottom(hint: str) -> None:
            h = f" {hint} "
            fill = max(1, modal_w - len(h) - 3)
            out.append(("class:border_modal", "╰" + "─" * fill))
            out.append(("class:hint", h))
            out.append(("class:border_modal", "─╯"))

        if ov == "help":
            top("Code With AI — Help & Keybindings")
            sections = [
                ("Shift+Tab", "Cycle mode (CHAT → AGENT → PLAN → SHELL)"),
                ("Ctrl+P", "Open searchable command palette"),
                ("Ctrl+G", "Switch provider & model"),
                ("Ctrl+E", "Select reasoning effort"),
                ("Ctrl+O", "Browse & attach context files"),
                ("Ctrl+R", "Expand / collapse tool output & diffs"),
                ("Ctrl+L", "Clear transcript"),
                ("PgUp/PgDn", "Scroll transcript (End = jump to latest)"),
                ("Alt+Enter", "Insert newline in prompt"),
                ("Esc", "Close overlay / cancel active request"),
                ("Ctrl+C×2", "Exit application"),
            ]
            for k, d in sections:
                line = f"{k:<12} {d}"[:inner_w]
                row([("class:brand", f"{k:<12} "), ("class:text", d[: max(0, inner_w - 13)])], len(line))
            row([], 0)
            row([("class:hint", "Commands: /agent /models /theme /sessions /test /rollback"[:inner_w])], min(inner_w, 57))
            bottom("Esc / Enter to close")
            return out

        if ov == "approval" and self.state.approval is not None:
            req = self.state.approval
            top(req.title)
            for wl in _wrap_preserving_words(req.detail, inner_w):
                row([("class:text", wl)], len(wl))
            if req.diff:
                row([], 0)
                for dl in req.diff.splitlines()[:10]:
                    clipped = dl[:inner_w]
                    sty = "class:diff_add" if dl.startswith("+") else ("class:diff_del" if dl.startswith("-") else "class:muted")
                    row([(sty, clipped)], len(clipped))
            row([], 0)
            opts = [("y", "Allow once"), ("a", "Always allow (session)"), ("n", "Deny")]
            line = "   ".join(f"[{k}] {lbl}" for k, lbl in opts)[:inner_w]
            row([("class:ok_bold", "[y] Allow once   "), ("class:warn_bold", "[a] Always allow   "), ("class:err_bold", "[n] Deny")], len(line))
            bottom("Press y / a / n")
            return out

        titles = {
            "palette": "Command Palette",
            "models": "Models & Providers",
            "effort": "Reasoning Effort",
            "sessions": "Saved Sessions",
            "files": f"Files — {os.path.basename(self.state.file_browser_dir) or self.state.file_browser_dir}/",
        }
        top(titles.get(ov, ov.title()))
        if ov in ("palette", "models", "files"):
            flt_disp = f"Filter: {self.state.overlay_filter}▌"[:inner_w]
            row([("class:accent", flt_disp)], len(flt_disp))
            out.append(("class:border_modal", "├" + "─" * (modal_w - 2) + "┤"))
            _nl(out)

        items = self.state.overlay_items
        max_rows = max(4, min(14, height - 10))
        if not items:
            row([("class:muted", "No matching items.")], 18)
        else:
            sel_idx = self.state.overlay_index % len(items)
            start = max(0, sel_idx - max_rows // 2)
            end = min(len(items), start + max_rows)
            start = max(0, end - max_rows)
            for i in range(start, end):
                it = items[i]
                is_sel = i == sel_idx
                lbl = str(it.get("label", ""))
                meta = str(it.get("meta", ""))
                max_lbl = max(12, inner_w - min(22, len(meta)) - 3)
                if len(lbl) > max_lbl:
                    lbl = lbl[: max_lbl - 1] + "…"
                avail_meta = max(0, inner_w - len(lbl) - 4)
                if len(meta) > avail_meta:
                    meta = meta[: max(0, avail_meta - 1)] + ("…" if avail_meta > 0 else "")
                marker = "❯ " if is_sel else "  "
                gap = max(1, inner_w - len(marker) - len(lbl) - len(meta))
                raw_txt = f"{marker}{lbl}{' ' * gap}{meta}"
                if is_sel:
                    row([("class:modal_sel", raw_txt)], len(raw_txt))
                else:
                    row([("class:text", marker + lbl), ("class:modal_bg", " " * gap), ("class:muted", meta)], len(raw_txt))

        bottom("↑↓ Move · Enter Select · Esc Close")
        return out

    # ── Key Bindings & Build ────────────────────────────────────────────────

    def _build_keybindings(self) -> KeyBindings:
        kb = KeyBindings()

        in_overlay = Condition(lambda: self.state.overlay is not None)
        in_approval = Condition(lambda: self.state.overlay == "approval")
        has_suggest = Condition(lambda: self.state.overlay is None and bool(self._current_suggestions))
        no_overlay = Condition(lambda: self.state.overlay is None)

        @kb.add("c-c", eager=True)
        def _ctrl_c(event: Any) -> None:
            if self.state.overlay is not None:
                self._close_overlay()
                return
            if self.state.busy:
                self._cancel_event.set()
                self.state.add_entry("system", title="Interrupted", content="Cancellation requested.")
                self._invalidate()
                return
            now = time.time()
            if now - self.state.pending_exit_ts <= 3.0:
                self.state.exit_reason = "exit"
                event.app.exit(result="exit")
            else:
                self.state.pending_exit_ts = now
                self._invalidate()

        @kb.add("escape", eager=True)
        def _esc(event: Any) -> None:
            if self.state.overlay is not None:
                self._close_overlay()
                return
            if self._current_suggestions:
                self._current_suggestions = []
                self._invalidate()
                return
            if self.state.busy:
                self._cancel_event.set()
                self.state.add_entry("system", title="Interrupted", content="Cancellation requested.")
                self._invalidate()

        @kb.add("s-tab", filter=no_overlay)
        def _cycle_mode(_event: Any) -> None:
            mode = self.state.cycle_mode()
            self.state.add_entry("system", title="Mode", content=f"{mode} — {MODE_DESCRIPTIONS[mode]}")
            self._invalidate()

        @kb.add("c-p")
        def _open_palette(_event: Any) -> None:
            if self.state.overlay == "palette":
                self._close_overlay()
            else:
                self._open_overlay("palette")

        @kb.add("c-e", filter=no_overlay)
        def _open_effort(_event: Any) -> None:
            self._open_overlay("effort")

        @kb.add("c-o", filter=no_overlay)
        def _open_files(_event: Any) -> None:
            self._open_overlay("files")

        @kb.add("c-r", filter=no_overlay)
        def _toggle_expand(_event: Any) -> None:
            self.state.collapsed_tools = not self.state.collapsed_tools
            self._invalidate()

        @kb.add("c-l", filter=no_overlay)
        def _clear(_event: Any) -> None:
            self.state.entries.clear()
            self.state.add_entry("welcome")
            self._invalidate()

        @kb.add("c-g", filter=no_overlay)
        def _models_shortcut(_event: Any) -> None:
            self._open_overlay("models")

        # Approval modal keys
        @kb.add("y", filter=in_approval, eager=True)
        def _approve(_event: Any) -> None:
            self._resolve_approval("allow")

        @kb.add("a", filter=in_approval, eager=True)
        def _approve_always(_event: Any) -> None:
            self._resolve_approval("always")

        @kb.add("n", filter=in_approval, eager=True)
        def _deny(_event: Any) -> None:
            self._resolve_approval("deny")

        # Overlay navigation
        @kb.add("up", filter=in_overlay, eager=True)
        def _ov_up(_event: Any) -> None:
            if self.state.overlay_items:
                self.state.overlay_index = (self.state.overlay_index - 1) % len(self.state.overlay_items)
                self._invalidate()

        @kb.add("down", filter=in_overlay, eager=True)
        def _ov_down(_event: Any) -> None:
            if self.state.overlay_items:
                self.state.overlay_index = (self.state.overlay_index + 1) % len(self.state.overlay_items)
                self._invalidate()

        @kb.add("enter", filter=in_overlay, eager=True)
        def _ov_enter(_event: Any) -> None:
            if self.state.overlay == "approval":
                self._resolve_approval("allow")
            elif self.state.overlay == "help":
                self._close_overlay()
            else:
                self._activate_overlay_item()

        # Suggestions navigation
        @kb.add("tab", filter=has_suggest, eager=True)
        def _sug_tab(_event: Any) -> None:
            self._accept_suggestion()
            self._invalidate()

        @kb.add("up", filter=has_suggest, eager=True)
        def _sug_up(_event: Any) -> None:
            self.state.suggest_index = (self.state.suggest_index - 1) % len(self._current_suggestions)
            self._invalidate()

        @kb.add("down", filter=has_suggest, eager=True)
        def _sug_down(_event: Any) -> None:
            self.state.suggest_index = (self.state.suggest_index + 1) % len(self._current_suggestions)
            self._invalidate()

        # Transcript scrolling
        @kb.add("pageup", filter=no_overlay)
        def _pgup(_event: Any) -> None:
            self.state.auto_scroll = False
            self.state.scroll_offset += 8
            self._invalidate()

        @kb.add("pagedown", filter=no_overlay)
        def _pgdn(_event: Any) -> None:
            self.state.scroll_offset = max(0, self.state.scroll_offset - 8)
            if self.state.scroll_offset == 0:
                self.state.auto_scroll = True
            self._invalidate()

        @kb.add("end", filter=no_overlay)
        def _end(_event: Any) -> None:
            self.state.scroll_offset = 0
            self.state.auto_scroll = True
            self._invalidate()

        # Input history navigation when no suggestions or overlay
        @kb.add("up", filter=no_overlay & ~has_suggest)
        def _hist_up(_event: Any) -> None:
            if self.input_buffer.document.cursor_position_row > 0 or not self.state.input_history:
                self.input_buffer.cursor_up()
                return
            if self.state.history_idx is None:
                self.state.history_draft = self.input_buffer.text
                self.state.history_idx = len(self.state.input_history) - 1
            elif self.state.history_idx > 0:
                self.state.history_idx -= 1
            self.input_buffer.text = self.state.input_history[self.state.history_idx]
            self.input_buffer.cursor_position = len(self.input_buffer.text)

        @kb.add("down", filter=no_overlay & ~has_suggest)
        def _hist_down(_event: Any) -> None:
            if self.state.history_idx is None:
                self.input_buffer.cursor_down()
                return
            if self.state.history_idx < len(self.state.input_history) - 1:
                self.state.history_idx += 1
                self.input_buffer.text = self.state.input_history[self.state.history_idx]
            else:
                self.state.history_idx = None
                self.input_buffer.text = self.state.history_draft
            self.input_buffer.cursor_position = len(self.input_buffer.text)

        # Enter sends (or accepts slash suggestion when typing exact /cmd prefix)
        @kb.add("enter", filter=no_overlay)
        def _submit(_event: Any) -> None:
            if self._current_suggestions and self.input_buffer.text.startswith("/") and " " not in self.input_buffer.text:
                kind, val, _ = self._current_suggestions[self.state.suggest_index % len(self._current_suggestions)]
                if kind == "cmd" and self.input_buffer.text != val:
                    self._accept_suggestion()
                    self._invalidate()
                    return
            text = self.input_buffer.text
            self.input_buffer.text = ""
            self._current_suggestions = []
            self._handle_submission(text)
            self._invalidate()

        # Alt+Enter or Ctrl+J inserts newline
        @kb.add("escape", "enter", filter=no_overlay)
        @kb.add("c-j", filter=no_overlay)
        def _newline(_event: Any) -> None:
            self.input_buffer.insert_text("\n")

        @kb.add("c-d", filter=no_overlay)
        def _ctrl_d(event: Any) -> None:
            if not self.input_buffer.text:
                self.state.exit_reason = "exit"
                event.app.exit(result="exit")

        return kb

    def build_application(self) -> Application:
        """Assemble and return the configured ``prompt_toolkit.Application``."""
        def _mouse_handler(mouse_event: Any) -> None:
            if mouse_event.event_type == MouseEventType.SCROLL_UP:
                self.state.auto_scroll = False
                self.state.scroll_offset += 3
                self._invalidate()
            elif mouse_event.event_type == MouseEventType.SCROLL_DOWN:
                self.state.scroll_offset = max(0, self.state.scroll_offset - 3)
                if self.state.scroll_offset == 0:
                    self.state.auto_scroll = True
                self._invalidate()

        transcript_ctrl = FormattedTextControl(self._render_transcript_fragments, focusable=False)
        transcript_ctrl.mouse_handler = _mouse_handler  # type: ignore[attr-defined]
        transcript_win = Window(content=transcript_ctrl, wrap_lines=False)

        thinking_win = ConditionalContainer(
            content=Window(content=FormattedTextControl(self._render_thinking_bar), height=1),
            filter=Condition(lambda: self.state.busy),
        )
        suggest_win = ConditionalContainer(
            content=Window(
                content=FormattedTextControl(self._render_suggestions),
                height=Dimension(min=1, max=8),
                style="class:suggest_bg",
            ),
            filter=Condition(lambda: self.state.overlay is None and bool(self._current_suggestions)),
        )

        # Hidden buffer for typing modal filter text when overlay is open
        modal_filter_win = ConditionalContainer(
            content=Window(content=BufferControl(buffer=self.overlay_input), height=0),
            filter=Condition(lambda: self.state.overlay in ("palette", "models", "files")),
        )

        composer_input = Window(
            content=BufferControl(buffer=self.input_buffer),
            height=Dimension(min=1, max=6),
            wrap_lines=True,
            get_line_prefix=lambda _lineno, _wrap: [("class:border_focus", " │ "), ("class:input_prompt", "❯ " if (_lineno == 0 and _wrap == 0) else "  ")],
        )

        composer_box = HSplit([
            Window(content=FormattedTextControl(self._render_composer_top), height=1),
            composer_input,
            Window(content=FormattedTextControl(self._render_composer_bottom), height=1),
        ])

        status_win = Window(content=FormattedTextControl(self._render_status), height=1)
        hints_win = Window(content=FormattedTextControl(self._render_keybinds), height=1)

        body = HSplit([
            transcript_win,
            thinking_win,
            suggest_win,
            composer_box,
            status_win,
            hints_win,
            modal_filter_win,
        ])

        modal_win = ConditionalContainer(
            content=Window(
                content=FormattedTextControl(self._render_modal),
                style="class:modal_bg",
                align=WindowAlign.LEFT,
            ),
            filter=Condition(lambda: self.state.overlay is not None),
        )

        root = FloatContainer(
            content=body,
            floats=[
                Float(
                    content=modal_win,
                    top=2,
                )
            ],
        )

        app = Application(
            layout=Layout(root, focused_element=composer_input),
            key_bindings=self._build_keybindings(),
            style=self._build_style(),
            full_screen=True,
            mouse_support=True,
            refresh_interval=0.12,
        )

        # Animate spinner smoothly while busy without polling when idle
        def _tick() -> None:
            while self.app is app and app.is_running:
                if self.state.busy:
                    self.state.spinner_idx = (self.state.spinner_idx + 1) % len(SPINNER_FRAMES)
                    try:
                        app.invalidate()
                    except Exception:
                        pass
                time.sleep(0.1)

        app.pre_run_callables.append(lambda: threading.Thread(target=_tick, daemon=True).start())
        self.app = app
        return app

    def run(self) -> str:
        """Run the full-screen TUI event loop. Returns ``'exit'`` or ``'classic'``."""
        app = self.build_application()
        res = app.run()
        return str(res or self.state.exit_reason or "exit")


def run_tui(
    session: Dict[str, Any],
    prompts: Optional[Dict[str, str]] = None,
    cwai_module: Any = None,
    root_dir: Optional[str] = None,
) -> str:
    """Launch the Code With AI full-screen TUI, falling back cleanly if unavailable."""
    if not HAS_PROMPT_TOOLKIT:
        print("TUI requires prompt_toolkit. Run: pip install prompt_toolkit")
        return "classic"
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("TUI requires an interactive terminal (TTY). Falling back to classic CLI.")
        return "classic"
    tui = CodingTUI(session=session, prompts=prompts, cwai_module=cwai_module, root_dir=root_dir)
    return tui.run()
