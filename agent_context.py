"""Context management, AST dependency analysis, and conversation memory."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


@dataclass
class FileMetadata:
    path: str
    size: int
    mtime: float
    imports: List[str] = field(default_factory=list)


class ConversationMemory:
    """Bounded conversation memory with simple compression."""

    def __init__(self, max_chars: int = 12000):
        self.max_chars = max_chars
        self.messages: List[Dict[str, str]] = []

    def add(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})
        self.compress_if_needed()

    def total_chars(self) -> int:
        return sum(len(m["content"]) for m in self.messages)

    def compress_if_needed(self) -> None:
        while self.total_chars() > self.max_chars and len(self.messages) > 2:
            # Keep system/first message if present, drop oldest non-system turn
            drop_idx = 1 if self.messages[0]["role"] == "system" else 0
            self.messages.pop(drop_idx)

    def clear(self) -> None:
        self.messages.clear()


class ProjectContext:
    """Tracks project files, metadata cache, and Python AST dependencies."""

    def __init__(self, root_dir: str):
        self.root_dir = os.path.realpath(root_dir)
        self.cache: Dict[str, FileMetadata] = {}

    def scan(self) -> Dict[str, FileMetadata]:
        seen: Set[str] = set()
        for dirpath, dirnames, filenames in os.walk(self.root_dir):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv", "venv", "node_modules"}]
            for fname in filenames:
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, self.root_dir)
                seen.add(rel)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                cached = self.cache.get(rel)
                if cached and cached.mtime == st.st_mtime and cached.size == st.st_size:
                    continue
                imports = self._extract_python_imports(full) if fname.endswith(".py") else []
                self.cache[rel] = FileMetadata(path=rel, size=st.st_size, mtime=st.st_mtime, imports=imports)
        for stale in list(self.cache.keys()):
            if stale not in seen:
                del self.cache[stale]
        return self.cache

    def _extract_python_imports(self, full_path: str) -> List[str]:
        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                tree = ast.parse(f.read(), filename=full_path)
        except SyntaxError:
            return []
        imports: List[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module.split(".")[0])
        return sorted(set(imports))

    def find_affected_files(self, changed_rel_path: str) -> List[str]:
        """Return files that import the changed Python module."""
        self.scan()
        stem = os.path.splitext(os.path.basename(changed_rel_path))[0]
        affected: List[str] = []
        for rel, meta in self.cache.items():
            if rel != changed_rel_path and stem in meta.imports:
                affected.append(rel)
        return sorted(affected)
