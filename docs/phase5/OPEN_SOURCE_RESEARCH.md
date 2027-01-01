# Open-Source Research & Integration Analysis

| Repository | License | Core Strengths | Resource / Dependency Fit | Integration Decision |
|---|---|---|---|---|
| [huggingface/smolagents](https://github.com/huggingface/smolagents) | Apache-2.0 | Minimalist code-agent loop, tool schemas | Lightweight, but pulls `huggingface_hub` | Adopted constrained-action loop pattern independently |
| [mem0ai/mem0](https://github.com/mem0ai/mem0) | Apache-2.0 | Categorized memory (working/episodic/semantic) | Heavy (vector DB / embeddings optional) | Implemented lightweight SQLite `agent_memory/` without vector DB |
| [Aider-AI/aider](https://github.com/Aider-AI/aider) | Apache-2.0 | Repo map, unified diff previews, git safety | Medium-heavy CLI dependencies | Already mirrored in `agent_index.py` & `agent_tools.py` |
| [OpenHands/OpenHands](https://github.com/OpenHands/OpenHands) | MIT | Sandboxed event-stream & action/observation loop | Heavy (Docker/runtime containers) | Adopted action/observation separation in `HarnessExecutionLoop` |
| [SWE-agent/SWE-agent](https://github.com/SWE-agent/SWE-agent) | MIT | Bounded ACI, strict test-based verification | Heavy (Docker/swe-bench) | Adopted strict `CompletionChecker` & retry limits |

**Policy Compliance:** No external heavy frameworks or mandatory cloud/vector services were added. All required patterns were implemented cleanly in standard-library Python + SQLite.
