"""Persistent project index, symbol extraction, dependency graph, and project memory."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
from typing import Dict, List, Optional, Set, Tuple

SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9]{16,})"),
    re.compile(r"(ghp_[A-Za-z0-9]{20,})"),
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*['\"]?)([A-Za-z0-9\-_]{12,})"),
]


def redact_secrets(text: str) -> str:
    result = text
    for pat in SECRET_PATTERNS:
        if pat.groups == 2:
            result = pat.sub(r"\1[REDACTED]", result)
        else:
            result = pat.sub("[REDACTED]", result)
    return result


class ProjectIndex:
    """Persistent JSON project index and memory with incremental SHA-256 updates."""

    INDEX_FILE = ".code_ai_index.json"
    MEMORY_FILE = ".code_ai_memory.json"

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.index_path = os.path.join(self.root_dir, self.INDEX_FILE)
        self.memory_path = os.path.join(self.root_dir, self.MEMORY_FILE)
        self.data: Dict = self._load_json(self.index_path, {"files": {}, "dependencies": {}})
        self.memory: Dict = self._load_json(self.memory_path, {"notes": []})

    def _load_json(self, path: str, default: Dict) -> Dict:
        if not os.path.exists(path):
            return dict(default)
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            return loaded if isinstance(loaded, dict) else dict(default)
        except Exception:
            return dict(default)

    def save(self) -> None:
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)

    def save_memory(self) -> None:
        with open(self.memory_path, "w", encoding="utf-8") as f:
            json.dump(self.memory, f, indent=2)

    def add_memory(self, note: str) -> None:
        self.memory.setdefault("notes", []).append(redact_secrets(note))
        self.save_memory()

    def clear_memory(self) -> None:
        self.memory = {"notes": []}
        self.save_memory()

    def _sha256(self, full_path: str) -> str:
        h = hashlib.sha256()
        with open(full_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    def _extract_python_info(self, full_path: str) -> Tuple[List[Dict], List[str]]:
        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                tree = ast.parse(f.read(), filename=full_path)
        except SyntaxError:
            return [], []
        symbols: List[Dict] = []
        imports: List[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append({"name": node.name, "type": "function", "line": node.lineno})
            elif isinstance(node, ast.ClassDef):
                symbols.append({"name": node.name, "type": "class", "line": node.lineno})
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module.split(".")[0])
        return symbols, sorted(set(imports))

    def update(self) -> Dict[str, List[str]]:
        """Incrementally update index. Returns added, modified, deleted."""
        old_files = self.data.get("files", {})
        current_files: Dict[str, Dict] = {}
        added, modified = [], []

        for dirpath, dirnames, filenames in os.walk(self.root_dir):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv", "venv", "node_modules"}]
            for fname in filenames:
                if fname in {self.INDEX_FILE, self.MEMORY_FILE}:
                    continue
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, self.root_dir)
                try:
                    digest = self._sha256(full)
                except OSError:
                    continue
                prev = old_files.get(rel)
                if prev and prev.get("sha256") == digest:
                    current_files[rel] = prev
                    continue
                symbols, imports = self._extract_python_info(full) if fname.endswith(".py") else ([], [])
                current_files[rel] = {"sha256": digest, "symbols": symbols, "imports": imports}
                if prev is None:
                    added.append(rel)
                else:
                    modified.append(rel)

        deleted = [p for p in old_files if p not in current_files]
        self.data["files"] = current_files
        self.data["dependencies"] = self._build_dep_graph(current_files)
        self.save()
        return {"added": sorted(added), "modified": sorted(modified), "deleted": sorted(deleted)}

    def _build_dep_graph(self, files: Dict[str, Dict]) -> Dict[str, List[str]]:
        stem_to_rel = {os.path.splitext(os.path.basename(r))[0]: r for r in files if r.endswith(".py")}
        graph: Dict[str, List[str]] = {}
        for rel, info in files.items():
            deps = [stem_to_rel[imp] for imp in info.get("imports", []) if imp in stem_to_rel and stem_to_rel[imp] != rel]
            graph[rel] = sorted(set(deps))
        return graph

    def find_circular_dependencies(self) -> List[List[str]]:
        graph = self.data.get("dependencies", {})
        cycles: List[List[str]] = []
        visited: Set[str] = set()
        stack: List[str] = []

        def dfs(node: str) -> None:
            visited.add(node)
            stack.append(node)
            for nxt in graph.get(node, []):
                if nxt in stack:
                    idx = stack.index(nxt)
                    cycles.append(stack[idx:] + [nxt])
                elif nxt not in visited:
                    dfs(nxt)
            stack.pop()

        for node in graph:
            if node not in visited:
                dfs(node)
        return cycles

    def search_symbols(self, query: str) -> List[Dict]:
        q = query.lower()
        results: List[Dict] = []
        for rel, info in self.data.get("files", {}).items():
            for sym in info.get("symbols", []):
                if q in sym["name"].lower():
                    results.append({"file": rel, **sym})
        return results

    def reverse_dependencies(self) -> Dict[str, List[str]]:
        """Return mapping of file -> list of files that depend on it."""
        rev: Dict[str, List[str]] = {rel: [] for rel in self.data.get("files", {})}
        for rel, deps in self.data.get("dependencies", {}).items():
            for dep in deps:
                rev.setdefault(dep, []).append(rel)
        return {k: sorted(set(v)) for k, v in rev.items()}

    def semantic_search(self, query: str, top_k: int = 10) -> List[Dict]:
        """Rank indexed files by token overlap across path, symbols, and imports."""
        tokens = [t for t in re.split(r"[^a-zA-Z0-9_]+", query.lower()) if t]
        if not tokens:
            return []
        scored: List[Dict] = []
        for rel, info in self.data.get("files", {}).items():
            haystack = " ".join(
                [rel.lower()]
                + [s["name"].lower() for s in info.get("symbols", [])]
                + [imp.lower() for imp in info.get("imports", [])]
            )
            score = sum(haystack.count(tok) for tok in tokens)
            if score > 0:
                scored.append({"file": rel, "score": score, "symbols": info.get("symbols", [])})
        scored.sort(key=lambda x: (-x["score"], x["file"]))
        return scored[:top_k]

    def retrieve_context(self, query: str, max_files: int = 5) -> List[str]:
        """Retrieve top relevant files and their direct dependents."""
        hits = self.semantic_search(query, top_k=max_files)
        rev = self.reverse_dependencies()
        selected: List[str] = []
        for h in hits:
            if h["file"] not in selected:
                selected.append(h["file"])
            for dep in rev.get(h["file"], []):
                if dep not in selected and len(selected) < max_files * 2:
                    selected.append(dep)
        return selected[:max_files]

    def search_memory(self, query: str) -> List[str]:
        q = query.lower()
        return [n for n in self.memory.get("notes", []) if q in n.lower()]

    def architecture_summary(self) -> str:
        files = self.data.get("files", {})
        total_syms = sum(len(v.get("symbols", [])) for v in files.values())
        cycles = self.find_circular_dependencies()
        return (
            f"Indexed files: {len(files)} | Symbols: {total_syms} | "
            f"Circular dependencies: {len(cycles)}"
        )
