"""
Session + persistent memory.

Session memory (in-memory for a single run):
    - files_read, files_written
    - commands (list of (cmd, exit_code))
    - errors (list of strings)
    - corrections (user feedback snippets)

Persistent memory (.mycode/memory.json):
    - key/value store of facts the agent remembered across sessions.

MYCODE.md loading walks upward from cwd and also consults ~/.mycode/MYCODE.md.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


PERSIST_PATH = Path(".mycode/memory.json")


class Memory:
    def __init__(self):
        self.files_read: list[str] = []
        self.files_written: list[str] = []
        self.commands: list[tuple[str, int]] = []
        self.errors: list[str] = []
        self.corrections: list[str] = []
        self.persistent: dict[str, str] = {}
        self._load()

    # ------------------------------------------------------------------
    # Persistent store
    # ------------------------------------------------------------------
    def _load(self):
        if PERSIST_PATH.exists():
            try:
                self.persistent = json.loads(PERSIST_PATH.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.persistent = {}

    def _save(self):
        PERSIST_PATH.parent.mkdir(parents=True, exist_ok=True)
        PERSIST_PATH.write_text(json.dumps(self.persistent, indent=2), encoding="utf-8")

    def remember(self, key: str, value: str):
        self.persistent[key] = value
        self._save()

    def recall(self, query: str) -> dict[str, str]:
        q = query.lower()
        return {k: v for k, v in self.persistent.items() if q in k.lower() or q in str(v).lower()}

    def forget(self, key: str) -> bool:
        if key in self.persistent:
            del self.persistent[key]
            self._save()
            return True
        return False

    # ------------------------------------------------------------------
    # Session logging
    # ------------------------------------------------------------------
    def log_read(self, path: str):
        self.files_read.append(path)

    def log_write(self, path: str):
        self.files_written.append(path)

    def log_command(self, cmd: str, exit_code: int):
        self.commands.append((cmd, exit_code))

    def log_error(self, msg: str):
        self.errors.append(msg)

    def log_correction(self, msg: str):
        self.corrections.append(msg)

    def summary(self) -> str:
        lines = []
        if self.files_read:
            lines.append(f"files read: {len(self.files_read)}")
        if self.files_written:
            lines.append(f"files written: {len(self.files_written)}")
        if self.commands:
            lines.append(f"commands run: {len(self.commands)}")
        if self.errors:
            lines.append(f"errors seen: {len(self.errors)}")
        if self.persistent:
            lines.append(f"persistent keys: {len(self.persistent)}")
        return "\n".join(lines) or "(empty)"


# ---------------------------------------------------------------------------
# MYCODE.md loader
# ---------------------------------------------------------------------------

def load_mycode_md(start: Path | None = None) -> str:
    """Concatenate MYCODE.md files: global then walked-up project chain (closest last)."""
    start = Path(start or os.getcwd()).resolve()
    chunks: list[tuple[str, str]] = []

    global_path = Path.home() / ".mycode" / "MYCODE.md"
    if global_path.exists():
        chunks.append((str(global_path), global_path.read_text(encoding="utf-8", errors="replace")))

    # walk from root down to cwd so closest wins
    ancestors = list(start.parents)[::-1] + [start]
    for d in ancestors:
        f = d / "MYCODE.md"
        if f.exists():
            try:
                chunks.append((str(f), f.read_text(encoding="utf-8", errors="replace")))
            except OSError:
                continue

    if not chunks:
        return ""

    parts = []
    for path, body in chunks:
        parts.append(f"<!-- {path} -->\n{body}")
    return "\n\n".join(parts)
