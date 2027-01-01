# Phase 6A — Live LLM, Obscura Browser & TUI Audit

**Repository:** `Uiop098/code-with-ai`  
**Branch:** `master` (`822c421`)  
**Status:** Clean working tree; audit-only (no source code modified)

---

## 1. Current Architecture & Provider Matrix

- **Providers (`agent_providers.py`):** `ProviderManager`, `ProviderConfig`, `ModelCapabilities`, `parse_constrained_action` — **VERIFIED** (mocked/scripted); **NOT VERIFIED** (live inference).
- **Harness (`agents/core/execution_loop.py`):** `HarnessExecutionLoop` integrates `SafeToolbox`, `MemoryManager`, `TaskManager`, `CompletionChecker`, `PermissionManager`, and `RuleEngine` — **VERIFIED**.
- **Command & Update Systems:** `CommandRegistry` (`command_system/`) and `UpdateChecker` / `VersionManager` (`update_manager/`) — **VERIFIED** (unit/mocked).

---

## 2. Runtime & Hardware Findings

- **CPU:** 2 cores (`nproc`) — **VERIFIED**
- **RAM:** 12 GiB total, ~8.4 GiB available (`free -h`) — **VERIFIED**
- **Disk:** 108 GiB (`/content`) — **VERIFIED**
- **GPU:** Unavailable — **NOT AVAILABLE**
- **Ollama / llama.cpp:** Not installed (`which ollama llama-cli llama-server` empty) — **NOT AVAILABLE**

---

## 3. Obscura Browser Research (`h4ckf0r0day/obscura`)

- **License:** `Apache-2.0` — **VERIFIED**
- **Description:** Headless browser for AI agents and web scraping (`h4ckf0r0day/obscura`) — **VERIFIED**
- **Integration Plan:**
  - Wrap Obscura CLI/MCP calls behind a dedicated browser tool adapter gated by `PermissionManager` (`access_network`) and `RuleEngine`.
  - Enforce SSRF protection (block `127.0.0.1`, `169.254.169.254`, private RFC1918 ranges) and treat all webpage content as untrusted input.
  - Record source URLs for all extracted text/snapshots.

---

## 4. TUI & Keyboard Handling Audit (`code_with_ai.py`)

- **Status Display:** Extend header/status bar to show active provider/model, Obscura browser status, internet status, and current task.
- **Ctrl+C During Task:** Catch `SIGINT` / `KeyboardInterrupt` in `HarnessExecutionLoop`, mark `TaskManager` state as `cancelled`/`interrupted`, stop new tool calls, preserve checkpoints, and return to main prompt.
- **Double Ctrl+C on Main Panel:** First press shows confirmation prompt; second press within window exits cleanly; expired window resets state.

---

## 5. Phase 6B Implementation Plan

1. **Unified Provider Hardening (`agent_providers.py`):** Add `test_connection()`, error classification, bounded retries, and default-model auto-selection when local endpoints are available.
2. **Browser Tool Adapter (`browser_tools/`):** Optional Obscura MCP/CLI wrapper with SSRF guard and `PermissionManager` gate.
3. **TUI & Signal Handling (`code_with_ai.py`, `agents/core/execution_loop.py`):** Live status refresh, `Ctrl+C` task cancellation, and double-`Ctrl+C` exit.
4. **Tests & Docs:** Deterministic mock HTTP server tests + `docs/phase6/PHASE6B_PROVIDER_INTEGRATION.md`.
