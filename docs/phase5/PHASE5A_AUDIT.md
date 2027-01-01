# Phase 5A — Real LLM Integration: Environment & Architecture Audit

**Repository:** `Uiop098/code-with-ai`  
**Working Directory:** `/content/code-with-ai`  
**Branch:** `master` (`810fa85`)  
**Status:** Clean working tree; 15/15 tests passing

---

## 1. Repository Audit

- **Main CLI:** `code_with_ai.py` (TUI, editor, slash commands `/agent`, `/rollback`, `/test`, `/index`, `/map`, `/symbols`, `/memory`, `/memory clear`).
- **Agent Modules:**
  - `agent_providers.py`: `ProviderConfig`, `ProviderManager`, OpenAI-compatible & Ollama & llama.cpp request building, streaming (`_stream_once`), fallback (`chat`), `discover_local_models`.
  - `agent_context.py`: `ProjectContext`, `ConversationMemory`, Python AST import extraction, `find_affected_files`, character-bounded memory compression.
  - `agent_index.py`: `ProjectIndex`, SHA-256 incremental indexing, symbol search, `reverse_dependencies`, `semantic_search`, `retrieve_context`, `redact_secrets`, `.code_ai_index.json`, `.code_ai_memory.json`.
  - `agent_tools.py`: `SafeToolbox`, `CheckpointManager`, `realpath`/`commonpath` path-traversal protection, `multi_file_edit`, `unified_diff_preview`, `run_command` (destructive-token guard), `run_tests` (`pytest`/`unittest`).
  - `agent_core.py`: `CodingAgent`, `PlanStep`, `ExecutionPlan`, `plan_task`, `execute_step`, `parse_traceback_locations`.
  - `agent_engine.py`: `AutonomousEngine`, `ExecutionState`, `VerificationEngine` (strict exit-code & zero-test rejection), `classify_failure`, interrupted-task resume, automatic rollback.
- **Test Suite (`tests/`):** `test_security.py`, `test_index.py`, `test_autonomous.py`, `test_phase4_challenges.py` (15/15 passing).

---

## 2. Current Architecture Diagram

```mermaid
flowchart TD
    U[User Request / CLI] --> C[CodingAgent.plan_task]
    C --> PM[ProviderManager.chat]
    PM -->|Fallback| P1[OpenAI / Ollama / llama.cpp]
    C --> E[AutonomousEngine.run]
    E --> S[CodingAgent.execute_step]
    S --> TB[SafeToolbox]
    TB --> CM[CheckpointManager]
    TB --> FS[Workspace Files]
    TB --> TR[run_tests: pytest / unittest]
    TR --> VE[VerificationEngine.verify_tests]
    VE -->|Pass| DONE[ExecutionState: completed]
    VE -->|Fail| RB[Rollback Checkpoints]
```

---

## 3. Provider Capability Matrix

| Capability | Ollama | llama.cpp | OpenAI-compatible | Status |
|---|---|---|---|---|
| Implementation exists | Yes (`agent_providers.py`) | Yes (`agent_providers.py`) | Yes (`agent_providers.py`) | Implemented |
| Model discovery | `GET /api/tags` | `GET /v1/models` | `GET /v1/models` | Implemented, unverified live |
| Streaming | NDJSON `_stream_once` | SSE `_stream_once` | SSE `_stream_once` | Implemented, unverified live |
| Provider fallback | Yes (`ProviderManager.chat`) | Yes | Yes | Implemented |
| Error & timeout handling | `urllib` timeout + `ProviderError` | `urllib` timeout + `ProviderError` | `urllib` timeout + `ProviderError` | Implemented |
| Tool/function calling | JSON-in-prompt only | JSON-in-prompt only | JSON-in-prompt only | No native `tools` schema yet |
| Live inference tested | No | No | No | Unverified |

---

## 4. Local Inference Environment Report

- **CPU:** 2 cores (`nproc`)
- **RAM:** 12 GiB total, ~10 GiB available (`free -h`)
- **GPU:** Unavailable (`nvidia-smi` not present)
- **Ollama:** Not installed (`which ollama` empty); `http://127.0.0.1:11434/api/tags` unreachable (`000`)
- **llama.cpp:** `llama-cli` / `llama-server` not installed; `http://127.0.0.1:8080/v1/models` returned `404`
- **Python:** 3.13.18, `pytest` 9.2.0

---

## 5. Current Limitations

1. All Phase 3–4 tests use `MockProviderManager` / `ScriptedProvider`; no live LLM inference has been executed.
2. `CodingAgent.plan_task` relies on the model returning raw JSON in text; no structured `tools` / function-calling loop or retry-on-malformed-JSON exists yet.
3. `AutonomousEngine.run` executes a static plan once; it does not re-prompt the LLM with failure diagnostics/tracebacks to self-repair.
4. No local model server (Ollama / llama.cpp) is currently running in this Colab container.

---

## 6. Scripted vs Real Inference Analysis

- **Where scripted providers are used:** `tests/test_autonomous.py` (`MockProviderManager`) and `tests/test_phase4_challenges.py` (`ScriptedProvider`) override `ProviderManager.chat()`.
- **How to connect a real model:** Instantiate `ProviderManager` with a real `ProviderConfig` (e.g., Ollama, llama.cpp, or OpenAI-compatible endpoint/key) and pass it to `CodingAgent(root_dir, provider_manager)` without changing any existing interfaces.

---

## 7. Recommended Integration Strategy

1. Add a `test_connection()` method to `ProviderManager` to validate endpoints before running tasks.
2. Add JSON-extraction/retry hardening in `CodingAgent.plan_task` and optional native `tools` support in `ProviderManager`.
3. Add a bounded LLM self-repair loop in `AutonomousEngine.run` that feeds `VerificationResult` + `parse_traceback_locations` back to `CodingAgent` on failure.
4. Wire `/agent <task>` in `code_with_ai.py` to `AutonomousEngine` using the active configured provider.

---

## 8. Phase 5B–5G Implementation Roadmap

- **Phase 5B — Real Provider Integration:** Add `test_connection()`, structured error reporting, and `/agent` CLI wiring in `agent_providers.py`, `code_with_ai.py`. Tests: connection/timeout/fallback tests.
- **Phase 5C — Model-Driven Autonomous Coding:** Harden `plan_task` JSON parsing + context injection from `ProjectIndex.retrieve_context` in `agent_core.py`. Tests: malformed-JSON recovery, context-aware planning.
- **Phase 5D — Code Execution & Self-Repair:** Feed `VerificationResult` and traceback locations back to the LLM for bounded repair in `agent_engine.py`. Tests: multi-turn self-repair with mocked/live responses.
- **Phase 5E — Reliability & Recovery:** Enhance `ExecutionState` persistence, duplicate-step guards, and rollback on repair exhaustion in `agent_engine.py`. Tests: crash/resume + rollback.
- **Phase 5F — Real-World Benchmarks:** Run non-destructive live-inference benchmark (create app, fix bug, run tests, recover) when a local/cloud endpoint is configured.
- **Phase 5G — Security & Final Release:** Full security audit, regression suite, documentation update, and release tag.

---

## 9. Risks & Mitigation Strategies

- **Malformed LLM JSON:** Mitigate with fenced-block extraction, schema validation, and bounded re-prompting.
- **Runaway loops / token cost:** Mitigate with strict `max_retries`, `ConversationMemory.max_chars`, and `ExecutionState` step limits.
- **Unsafe model-generated commands:** Mitigate via `SafeToolbox` (`realpath`/`commonpath` + `DESTRUCTIVE_TOKENS` approval gate).

---

## Independent Verification & Audit Confidence

- **Verification Passes Completed:** 3 independent passes (Pass 1: Repository & Architecture; Pass 2: Provider & Environment; Pass 3: Execution Pipeline, Security & Regression).
- **Git Status:** `master` at `810fa85`, only `docs/` untracked; no application source or test files modified.
- **Regression Test Results:** `PYTHONPATH=/content/code-with-ai pytest -v tests/` — **15/15 passed** (using mocked/scripted providers).

### Reality Check (Source-Verified)
1. **Can the current project connect to a real LLM?** Yes, `ProviderManager.chat()` in `agent_providers.py` uses `urllib.request` to call OpenAI-compatible (`/v1/chat/completions`), Ollama (`/api/chat`), and llama.cpp endpoints, though live inference is **UNVERIFIED** in this environment.
2. **OpenAI-compatible / llama.cpp / Ollama support:** Implemented in `ProviderManager._build_request()` and `_complete_once()` / `_stream_once()`.
3. **Can a real model invoke tools?** Only via JSON-in-prompt (`CodingAgent.plan_task`); native `tools` / function-calling schema is **NOT IMPLEMENTED**.
4. **Multi-step model-driven execution & context:** `AutonomousEngine.run()` executes a static `ExecutionPlan` sequentially; dynamic multi-turn re-prompting on failure is **NOT IMPLEMENTED**.
5. **Interrupted real inference recovery:** `AutonomousEngine` persists `ExecutionState` between plan steps (`resume=True`), not mid-stream HTTP token recovery.
6. **Test scope:** Existing tests prove simulated/scripted execution, not live LLM capability.

### Provider Capability Matrix (5-Tier Status)
| Capability | Status |
|---|---|
| `ProviderManager` / `ProviderConfig` | IMPLEMENTED AND TESTED (with mocked `chat`) |
| OpenAI-compatible / Ollama / llama.cpp endpoints | IMPLEMENTED BUT NOT TESTED (live) |
| Model discovery (`discover_local_models`) | IMPLEMENTED BUT NOT TESTED (live) |
| Streaming (`_stream_once`) | IMPLEMENTED BUT NOT TESTED (live) |
| Timeout & fallback (`ProviderManager.chat`) | IMPLEMENTED BUT NOT TESTED (live) |
| Connection validation (`test_connection`) | NOT IMPLEMENTED |
| Native tool/function calling | NOT IMPLEMENTED |
| Local Ollama / llama.cpp server in runtime | ENVIRONMENT BLOCKED (not installed/running) |

### Security Findings
- `SafeToolbox.resolve_safe_path` and `CheckpointManager` enforce `realpath` + `commonpath` workspace boundaries.
- `SafeToolbox.run_command` blocks `DESTRUCTIVE_TOKENS` unless `approval_cb` returns `True`.
- `agent_index.redact_secrets` redacts common API key patterns from persistent memory.
- **Gaps:** No output size cap on `run_command` stdout/stderr; `/agent` in `code_with_ai.py` is currently a stub message.

### Audit Confidence: **MEDIUM**
- **Reason:** All repository, architecture, security, and regression claims (15/15 tests) are **HIGH**-confidence verified against actual source code and command output. Overall confidence is **MEDIUM** because live LLM inference, streaming, and local model discovery remain **UNVERIFIED** due to no local Ollama/llama.cpp server or API key in this environment.

