"""Permission layer — ask the user before risky actions."""

from __future__ import annotations

import os
import re
import shlex

from rich.console import Console
from rich.prompt import Confirm

console = Console()

RISKY_COMMAND_PATTERNS = [
    re.compile(r"\brm\b"),
    re.compile(r"\bsudo\b"),
    re.compile(r"\bdel\b", re.IGNORECASE),
    re.compile(r"\brmdir\b"),
    re.compile(r"\bmv\b"),
    re.compile(r"\bpip\s+install\b"),
    re.compile(r"\bnpm\s+install\b"),
    re.compile(r"\bnpm\s+(remove|uninstall)\b"),
    re.compile(r"\bgit\s+commit\b"),
    re.compile(r"\bgit\s+push\b"),
    re.compile(r"\bgit\s+reset\b"),
    re.compile(r"\bgit\s+checkout\b"),
    re.compile(r"\bdrop\s+table\b", re.IGNORECASE),
    re.compile(r"\bmkfs\b"),
    re.compile(r":(){:"),  # fork bomb signature
    re.compile(r">\s*/dev/sd"),
    re.compile(r"\bcurl\b.*\|\s*sh"),
    re.compile(r"\bwget\b.*\|\s*sh"),
]

READONLY_ALLOWED = {
    "read_file", "list_files", "directory_tree", "search_files", "find_function",
    "get_outline", "get_function", "which", "get_env", "get_cwd",
    "git_status", "git_diff", "git_log", "recall",
}


class PermissionManager:
    def __init__(self, trust_mode: str = "ask"):
        self.trust_mode = trust_mode.lower()
        self.session_approved: set[str] = set()  # tokens like "cmd:pytest" that the user said yes-to-all for

    # ------------------------------------------------------------------
    def is_risky_command(self, command: str) -> bool:
        for pat in RISKY_COMMAND_PATTERNS:
            if pat.search(command):
                return True
        return False

    def check_tool(self, tool_name: str, args: dict) -> tuple[bool, str | None]:
        """Return (allowed, reason_denied_or_none). May prompt the user."""
        if self.trust_mode == "auto":
            return True, None

        if self.trust_mode == "readonly":
            if tool_name not in READONLY_ALLOWED:
                return False, f"readonly mode: {tool_name} is not permitted"
            return True, None

        # "ask" mode
        prompt = self._prompt_for(tool_name, args)
        if prompt is None:
            return True, None

        key = f"{tool_name}:{prompt}"
        if key in self.session_approved:
            return True, None

        console.print()
        console.print(f"[bold yellow]⚠ {tool_name}[/bold yellow]")
        for line in prompt.splitlines():
            console.print(f"  {line}")
        ok = Confirm.ask("Proceed?", default=False)
        if ok:
            return True, None
        return False, "user denied"

    # ------------------------------------------------------------------
    def _prompt_for(self, tool: str, args: dict) -> str | None:
        """Return a preview string if the tool needs confirmation, else None."""
        if tool == "write_file":
            path = args.get("path", "")
            if os.path.exists(path):
                return f"overwriting existing file: {path}"
            return None
        if tool == "edit_file":
            return f"editing file: {args.get('path', '')}"
        if tool == "delete_file":
            return f"deleting (moving to trash): {args.get('path', '')}"
        if tool == "rename_file":
            return f"rename: {args.get('old_path','')} -> {args.get('new_path','')}"
        if tool == "run_command":
            cmd = args.get("command", "")
            if self.is_risky_command(cmd):
                return f"shell command: {cmd}"
            return None
        if tool == "run_interactive":
            return f"interactive shell: {args.get('command','')}"
        if tool == "search_replace_all":
            return (
                f"bulk replace in {args.get('directory','.')} "
                f"({args.get('pattern','')} -> {args.get('replacement','')})"
            )
        if tool == "git_add" or tool == "git_commit":
            return f"{tool}: {args}"
        return None
