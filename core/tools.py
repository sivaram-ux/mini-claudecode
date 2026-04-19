"""
Tool implementations for mycode.

Each tool is registered with:
  - ToolSchema (provider-facing JSON schema)
  - python implementation: fn(args: dict) -> str (human-readable result)

The registry is a simple dict of name -> (schema, impl).
"""

from __future__ import annotations

import ast
import difflib
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .providers import ToolSchema


REGISTRY: dict = {}


def tool(name: str, description: str, parameters: dict):
    """Decorator — register a function as a tool."""
    def deco(fn):
        REGISTRY[name] = (ToolSchema(name=name, description=description, parameters=parameters), fn)
        return fn
    return deco


def all_schemas() -> list[ToolSchema]:
    return [schema for schema, _ in REGISTRY.values()]


def call_tool(name: str, args: dict) -> tuple[str, bool]:
    """Run a tool. Returns (output_text, is_error)."""
    if name not in REGISTRY:
        return (f"unknown tool: {name}", True)
    _, fn = REGISTRY[name]
    try:
        result = fn(args or {})
        if isinstance(result, tuple):
            return result
        return (str(result), False)
    except Exception as e:
        return (f"{type(e).__name__}: {e}", True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TRASH_DIR = Path(".mycode/trash")
_DEFAULT_IGNORE = {".git", "__pycache__", "node_modules", ".venv", "venv", ".mycode"}


def _truncate(text: str, limit: int = 20_000) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit // 2]
    tail = text[-limit // 2 :]
    return f"{head}\n\n[... {len(text) - limit} chars truncated ...]\n\n{tail}"


def _diff(old: str, new: str, path: str) -> str:
    diff = difflib.unified_diff(
        old.splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
        n=3,
    )
    return "".join(diff) or "(no textual difference)"


# ---------------------------------------------------------------------------
# File operations
# ---------------------------------------------------------------------------

@tool(
    "read_file",
    "Read a text file. Optionally restrict to a line range (1-indexed, inclusive).",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "start_line": {"type": "integer"},
            "end_line": {"type": "integer"},
        },
        "required": ["path"],
    },
)
def read_file(args):
    path = args["path"]
    start = args.get("start_line")
    end = args.get("end_line")
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    if start or end:
        s = (start or 1) - 1
        e = end or len(lines)
        selected = lines[s:e]
        numbered = [f"{i + s + 1:>5}  {ln.rstrip()}" for i, ln in enumerate(selected)]
        return "\n".join(numbered)
    numbered = [f"{i+1:>5}  {ln.rstrip()}" for i, ln in enumerate(lines)]
    return _truncate("\n".join(numbered))


@tool(
    "write_file",
    "Write content to a file (creating or overwriting). Use edit_file for surgical edits on existing files.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
)
def write_file(args):
    path = args["path"]
    content = args["content"]
    existed = os.path.exists(path)
    old = ""
    if existed:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            old = f.read()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    if existed:
        d = _diff(old, content, path)
        return f"overwrote {path} ({len(content)} bytes)\n\n{_truncate(d, 5000)}"
    return f"created {path} ({len(content)} bytes)"


@tool(
    "edit_file",
    "Replace one exact occurrence of old_str with new_str in a file. Fails if old_str is missing or non-unique.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old_str": {"type": "string"},
            "new_str": {"type": "string"},
        },
        "required": ["path", "old_str", "new_str"],
    },
)
def edit_file(args):
    path = args["path"]
    old = args["old_str"]
    new = args["new_str"]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    count = text.count(old)
    if count == 0:
        return (f"edit_file: old_str not found in {path}. Read the file first.", True)
    if count > 1:
        return (f"edit_file: old_str appears {count} times in {path}; include more context to make it unique.", True)
    updated = text.replace(old, new, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(updated)
    d = _diff(text, updated, path)
    return f"edited {path}\n\n{_truncate(d, 5000)}"


@tool(
    "create_file",
    "Create a new file. Fails if the file already exists.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
)
def create_file(args):
    path = args["path"]
    if os.path.exists(path):
        return (f"create_file: {path} already exists; use edit_file or write_file", True)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(args["content"])
    return f"created {path}"


@tool(
    "delete_file",
    "Move a file into .mycode/trash/ (soft delete). Never hard deletes.",
    {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
)
def delete_file(args):
    path = Path(args["path"])
    if not path.exists():
        return (f"delete_file: {path} does not exist", True)
    _TRASH_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    dest = _TRASH_DIR / f"{ts}-{path.name}"
    shutil.move(str(path), str(dest))
    return f"moved {path} -> {dest}"


@tool(
    "rename_file",
    "Rename or move a file.",
    {
        "type": "object",
        "properties": {
            "old_path": {"type": "string"},
            "new_path": {"type": "string"},
        },
        "required": ["old_path", "new_path"],
    },
)
def rename_file(args):
    old = Path(args["old_path"])
    new = Path(args["new_path"])
    if not old.exists():
        return (f"rename_file: {old} does not exist", True)
    new.parent.mkdir(parents=True, exist_ok=True)
    os.rename(old, new)
    return f"renamed {old} -> {new}"


@tool(
    "list_files",
    "List files in a directory, optionally filtering by a glob pattern.",
    {
        "type": "object",
        "properties": {
            "directory": {"type": "string"},
            "pattern": {"type": "string"},
        },
        "required": ["directory"],
    },
)
def list_files(args):
    d = Path(args["directory"])
    pattern = args.get("pattern")
    if not d.exists():
        return (f"list_files: {d} does not exist", True)
    results = []
    for entry in sorted(d.iterdir()):
        name = entry.name
        if name in _DEFAULT_IGNORE:
            continue
        if pattern and not fnmatch.fnmatch(name, pattern):
            continue
        kind = "d" if entry.is_dir() else "f"
        size = entry.stat().st_size if entry.is_file() else 0
        results.append(f"{kind} {size:>10}  {name}")
    return "\n".join(results) or "(empty)"


@tool(
    "directory_tree",
    "Show a tree view of a directory up to max_depth.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "max_depth": {"type": "integer"},
        },
        "required": ["path"],
    },
)
def directory_tree(args):
    root = Path(args["path"])
    max_depth = args.get("max_depth", 3)
    lines = [str(root)]

    def walk(d: Path, prefix: str, depth: int):
        if depth > max_depth:
            return
        try:
            entries = sorted([e for e in d.iterdir() if e.name not in _DEFAULT_IGNORE])
        except OSError:
            return
        for i, entry in enumerate(entries):
            last = i == len(entries) - 1
            branch = "└── " if last else "├── "
            lines.append(prefix + branch + entry.name)
            if entry.is_dir():
                extension = "    " if last else "│   "
                walk(entry, prefix + extension, depth + 1)

    if root.is_dir():
        walk(root, "", 1)
    return _truncate("\n".join(lines))


# ---------------------------------------------------------------------------
# Shell
# ---------------------------------------------------------------------------

@tool(
    "run_command",
    "Run a shell command. Returns exit code, stdout, and stderr.",
    {
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "cwd": {"type": "string"},
            "timeout": {"type": "integer"},
        },
        "required": ["command"],
    },
)
def run_command(args):
    cmd = args["command"]
    cwd = args.get("cwd") or None
    timeout = args.get("timeout", 60)
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=cwd,
            timeout=timeout,
            capture_output=True,
            text=True,
        )
    except subprocess.TimeoutExpired as e:
        return (f"timeout after {timeout}s\nstdout: {e.stdout or ''}\nstderr: {e.stderr or ''}", True)
    out = f"exit {proc.returncode}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    return (_truncate(out), proc.returncode != 0)


@tool(
    "run_interactive",
    "Run a command, feeding a list of strings to stdin (one per line).",
    {
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "inputs": {"type": "array", "items": {"type": "string"}},
            "timeout": {"type": "integer"},
        },
        "required": ["command"],
    },
)
def run_interactive(args):
    cmd = args["command"]
    inputs = args.get("inputs", [])
    timeout = args.get("timeout", 120)
    stdin_data = "\n".join(inputs) + "\n" if inputs else ""
    try:
        proc = subprocess.run(
            cmd, shell=True, input=stdin_data, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as e:
        return (f"timeout after {timeout}s", True)
    out = f"exit {proc.returncode}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    return (_truncate(out), proc.returncode != 0)


@tool(
    "which",
    "Check whether a binary is on PATH. Returns its path or 'not found'.",
    {
        "type": "object",
        "properties": {"binary": {"type": "string"}},
        "required": ["binary"],
    },
)
def which(args):
    p = shutil.which(args["binary"])
    return p or "not found"


@tool(
    "get_env",
    "Read an environment variable.",
    {
        "type": "object",
        "properties": {"key": {"type": "string"}},
        "required": ["key"],
    },
)
def get_env(args):
    return os.environ.get(args["key"], "(unset)")


@tool(
    "set_cwd",
    "Change the current working directory for subsequent shell commands.",
    {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
)
def set_cwd(args):
    os.chdir(args["path"])
    return f"cwd = {os.getcwd()}"


@tool(
    "get_cwd",
    "Report the current working directory.",
    {"type": "object", "properties": {}},
)
def get_cwd(args):
    return os.getcwd()


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def _iter_files(directory: str, file_glob: str | None):
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in _DEFAULT_IGNORE]
        for f in files:
            if file_glob and not fnmatch.fnmatch(f, file_glob):
                continue
            yield os.path.join(root, f)


@tool(
    "search_files",
    "Grep-style regex search across files. Returns matches with file:line:content.",
    {
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "directory": {"type": "string"},
            "file_glob": {"type": "string"},
        },
        "required": ["pattern", "directory"],
    },
)
def search_files(args):
    pat = re.compile(args["pattern"])
    out = []
    count = 0
    for path in _iter_files(args["directory"], args.get("file_glob")):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    if pat.search(line):
                        out.append(f"{path}:{i}: {line.rstrip()}")
                        count += 1
                        if count > 500:
                            out.append("[... truncated at 500 matches ...]")
                            return "\n".join(out)
        except OSError:
            continue
    return "\n".join(out) or "(no matches)"


@tool(
    "search_replace_all",
    "Regex-based bulk find-and-replace across files. Reports modified files.",
    {
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "replacement": {"type": "string"},
            "directory": {"type": "string"},
            "file_glob": {"type": "string"},
        },
        "required": ["pattern", "replacement", "directory"],
    },
)
def search_replace_all(args):
    pat = re.compile(args["pattern"])
    repl = args["replacement"]
    changed = []
    for path in _iter_files(args["directory"], args.get("file_glob")):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        new = pat.sub(repl, text)
        if new != text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append(path)
    return "modified:\n" + "\n".join(changed) if changed else "no matches"


@tool(
    "find_function",
    "Find definitions of a function/class/type name across Python, JS, TS, Go, Rust, Java, Ruby, PHP, C/C++ files in a directory.",
    {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "directory": {"type": "string"},
        },
        "required": ["name", "directory"],
    },
)
def find_function(args):
    name = args["name"]
    results = []
    esc = re.escape(name)
    patterns = [
        re.compile(rf"\bdef\s+{esc}\b"),
        re.compile(rf"\bclass\s+{esc}\b"),
        re.compile(rf"\b(?:async\s+)?function\s+{esc}\b"),
        re.compile(rf"\b(?:const|let|var)\s+{esc}\s*[:=]"),
        re.compile(rf"\bexport\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|interface|type|enum)\s+{esc}\b"),
        re.compile(rf"\binterface\s+{esc}\b"),
        re.compile(rf"\btype\s+{esc}\s*="),
        re.compile(rf"\bstruct\s+{esc}\b"),
        re.compile(rf"\bfn\s+{esc}\b"),
        re.compile(rf"\bfunc\s+{esc}\b"),
        re.compile(rf"\btrait\s+{esc}\b"),
        re.compile(rf"\bimpl(?:<[^>]+>)?\s+{esc}\b"),
        re.compile(rf"\bmodule\s+{esc}\b"),
    ]
    exts = (
        ".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs",
        ".go", ".rs", ".java", ".kt", ".rb", ".php",
        ".c", ".h", ".cpp", ".hpp", ".cc", ".vue", ".svelte", ".astro",
    )
    for path in _iter_files(args["directory"], None):
        if not path.endswith(exts):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    for pat in patterns:
                        if pat.search(line):
                            results.append(f"{path}:{i}: {line.rstrip()}")
                            break
        except OSError:
            continue
    return "\n".join(results) or f"no definition of {name} found"


# ---------------------------------------------------------------------------
# Code analysis
# ---------------------------------------------------------------------------

_OUTLINE_PATTERNS: dict[tuple[str, ...], list[tuple[str, str]]] = {
    (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"): [
        ("import", r"^\s*(import\b.*|export\s+(?:\*|\{).*from.*)"),
        ("export", r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|var|interface|type|enum)\s+\w+"),
        ("component", r"^\s*(?:export\s+(?:default\s+)?)?(?:function|const)\s+([A-Z]\w*)\s*(?:[=:]|\()"),
        ("function", r"^\s*(?:async\s+)?function\s+\w+\s*\("),
        ("class", r"^\s*(?:abstract\s+)?class\s+\w+"),
        ("interface", r"^\s*(?:export\s+)?interface\s+\w+"),
        ("type", r"^\s*(?:export\s+)?type\s+\w+\s*="),
        ("arrow", r"^\s*(?:export\s+(?:default\s+)?)?(?:const|let)\s+\w+\s*(?::\s*[\w<>\[\],\s|&]+)?\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>"),
        ("hook", r"^\s*(?:export\s+)?(?:function|const)\s+(use[A-Z]\w*)"),
    ],
    (".go",): [
        ("import", r"^\s*import\s+"),
        ("func", r"^\s*func\s+(?:\([^)]+\)\s+)?\w+\s*\("),
        ("type", r"^\s*type\s+\w+\s+(?:struct|interface|=)"),
    ],
    (".rs",): [
        ("use", r"^\s*use\s+"),
        ("fn", r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+\w+"),
        ("struct", r"^\s*(?:pub\s+)?struct\s+\w+"),
        ("enum", r"^\s*(?:pub\s+)?enum\s+\w+"),
        ("trait", r"^\s*(?:pub\s+)?trait\s+\w+"),
        ("impl", r"^\s*impl(?:<[^>]+>)?\s+\w+"),
    ],
    (".java", ".kt"): [
        ("import", r"^\s*import\s+"),
        ("class", r"^\s*(?:public\s+|private\s+|abstract\s+|final\s+|open\s+)*(?:class|interface|object)\s+\w+"),
        ("method", r"^\s*(?:public\s+|private\s+|protected\s+|static\s+|final\s+|override\s+|fun\s+)+\w+\s*\("),
    ],
    (".rb",): [
        ("require", r"^\s*require\s+"),
        ("class", r"^\s*class\s+\w+"),
        ("module", r"^\s*module\s+\w+"),
        ("def", r"^\s*def\s+\w+"),
    ],
    (".php",): [
        ("use", r"^\s*use\s+"),
        ("class", r"^\s*(?:abstract\s+|final\s+)?class\s+\w+"),
        ("function", r"^\s*(?:public\s+|private\s+|protected\s+|static\s+)*function\s+\w+"),
    ],
    (".c", ".h", ".cpp", ".hpp", ".cc"): [
        ("include", r"^\s*#include\s+"),
        ("struct", r"^\s*(?:typedef\s+)?struct\s+\w*"),
        ("class", r"^\s*(?:template\s*<[^>]+>\s*)?class\s+\w+"),
        ("function", r"^\s*[\w:*&<>\s]+\s+\w+\s*\([^;]*\)\s*\{?\s*$"),
    ],
    (".css", ".scss", ".sass"): [
        ("import", r"^\s*@import\s+"),
        ("at-rule", r"^\s*@(?:media|keyframes|font-face|layer|supports|tailwind|apply|screen)\b.*"),
        ("selector", r"^\s*([.#:&][\w\-:()\s,.>+~*\[\]=\"']+?)\s*\{"),
    ],
    (".html", ".vue", ".svelte", ".astro"): [
        ("script", r"^\s*<script\b"),
        ("style", r"^\s*<style\b"),
        ("template", r"^\s*<template\b"),
        ("section", r"^\s*<(?:header|footer|main|nav|section|article|aside|dialog)\b"),
        ("component", r"^\s*<[A-Z]\w*"),
        ("id", r"id\s*=\s*[\"']([\w\-]+)[\"']"),
    ],
    (".json",): [
        ("key", r"^\s*\"([\w\-]+)\"\s*:"),
    ],
    (".yml", ".yaml"): [
        ("top-key", r"^([\w\-]+):"),
    ],
    (".md", ".mdx"): [
        ("heading", r"^(#{1,6})\s+(.+)"),
        ("code-fence", r"^```(\w+)"),
    ],
    (".sql",): [
        ("stmt", r"^\s*(CREATE|ALTER|DROP|INSERT|UPDATE|DELETE|SELECT)\b"),
    ],
    (".toml",): [
        ("section", r"^\s*\[([\w\-.]+)\]"),
    ],
}


def _py_outline(src: str) -> str:
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return f"SyntaxError: {e}"
    lines = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for n in node.names:
                lines.append(f"L{node.lineno:>4}  import {n.name}")
        elif isinstance(node, ast.ImportFrom):
            lines.append(f"L{node.lineno:>4}  from {node.module} import {', '.join(n.name for n in node.names)}")
        elif isinstance(node, ast.ClassDef):
            lines.append(f"L{node.lineno:>4}  class {node.name}")
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args_ = ", ".join(a.arg for a in m.args.args)
                    lines.append(f"L{m.lineno:>4}    def {m.name}({args_})")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args_ = ", ".join(a.arg for a in node.args.args)
            lines.append(f"L{node.lineno:>4}  def {node.name}({args_})")
    return "\n".join(lines) or "(empty outline)"


@tool(
    "get_outline",
    "Return a structural outline of a source file (imports, types, functions, components, CSS selectors, HTML sections, etc.). Supports Python, JS/TS/JSX/TSX, Vue, Svelte, Astro, Go, Rust, Java, Kotlin, Ruby, PHP, C/C++, CSS/SCSS, HTML, JSON, YAML, TOML, SQL, Markdown.",
    {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
)
def get_outline(args):
    path = args["path"]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()

    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""

    if ext == ".py":
        return _py_outline(src)

    patterns_for_ext = None
    for exts, pats in _OUTLINE_PATTERNS.items():
        if ext in exts:
            patterns_for_ext = pats
            break

    if patterns_for_ext is None:
        return "outline: unsupported file type — use read_file instead"

    lines = []
    compiled = [(label, re.compile(p)) for label, p in patterns_for_ext]
    for i, line in enumerate(src.splitlines(), 1):
        for label, pat in compiled:
            if pat.search(line):
                stripped = line.strip()
                if len(stripped) > 140:
                    stripped = stripped[:140] + "…"
                lines.append(f"L{i:>4}  [{label}] {stripped}")
                break

    if not lines:
        return "(no top-level declarations found)"
    if len(lines) > 400:
        lines = lines[:400] + [f"[... {len(lines)-400} more entries truncated ...]"]
    return "\n".join(lines)


@tool(
    "get_function",
    "Return the source of a named function or class from a file.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "function_name": {"type": "string"},
        },
        "required": ["path", "function_name"],
    },
)
def get_function(args):
    path = args["path"]
    name = args["function_name"]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()

    if path.endswith(".py"):
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            return (f"SyntaxError: {e}", True)
        lines = src.splitlines()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
                start = node.lineno - 1
                end = getattr(node, "end_lineno", start + 1)
                return "\n".join(lines[start:end])
        return (f"{name} not found in {path}", True)

    # heuristic for non-Python: grab a brace-balanced block
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if re.search(rf"\b{re.escape(name)}\b", line) and ("function" in line or "=>" in line or "class" in line):
            depth = 0
            collected = []
            started = False
            for j in range(i, len(lines)):
                collected.append(lines[j])
                depth += lines[j].count("{") - lines[j].count("}")
                if "{" in lines[j]:
                    started = True
                if started and depth <= 0:
                    return "\n".join(collected)
            return "\n".join(collected)
    return (f"{name} not found in {path}", True)


# ---------------------------------------------------------------------------
# Git
# ---------------------------------------------------------------------------

def _git(cmd: list[str]) -> tuple[str, bool]:
    try:
        proc = subprocess.run(["git"] + cmd, capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return ("git not installed", True)
    out = proc.stdout + (f"\nstderr: {proc.stderr}" if proc.stderr else "")
    return (_truncate(out), proc.returncode != 0)


@tool("git_status", "Show the git working tree status.",
      {"type": "object", "properties": {}})
def git_status(args):
    return _git(["status", "--short", "--branch"])


@tool("git_diff", "Show unstaged git diff; optionally scope to a single file.",
      {"type": "object", "properties": {"file": {"type": "string"}}})
def git_diff(args):
    cmd = ["diff"]
    if args.get("file"):
        cmd.append(args["file"])
    return _git(cmd)


@tool("git_log", "Show the last N git commits.",
      {"type": "object", "properties": {"n": {"type": "integer"}}})
def git_log(args):
    n = args.get("n", 10)
    return _git(["log", f"-n{n}", "--oneline", "--decorate"])


@tool("git_add", "Stage files for commit.",
      {"type": "object",
       "properties": {"files": {"type": "array", "items": {"type": "string"}}},
       "required": ["files"]})
def git_add(args):
    return _git(["add", *args["files"]])


@tool("git_commit", "Create a git commit.",
      {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]})
def git_commit(args):
    return _git(["commit", "-m", args["message"]])


# ---------------------------------------------------------------------------
# Memory tools (bind to the singleton in core.memory at runtime)
# ---------------------------------------------------------------------------

_MEMORY = None


def bind_memory(mem):
    global _MEMORY
    _MEMORY = mem


@tool("remember", "Persist a fact to long-term memory.",
      {"type": "object",
       "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
       "required": ["key", "value"]})
def remember(args):
    if _MEMORY is None:
        return ("memory not initialized", True)
    _MEMORY.remember(args["key"], args["value"])
    return f"remembered: {args['key']}"


@tool("recall", "Recall facts from long-term memory matching a query (substring on keys/values).",
      {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]})
def recall(args):
    if _MEMORY is None:
        return ("memory not initialized", True)
    hits = _MEMORY.recall(args["query"])
    if not hits:
        return "(no matches)"
    return "\n".join(f"{k}: {v}" for k, v in hits.items())


@tool("forget", "Remove a key from long-term memory.",
      {"type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"]})
def forget(args):
    if _MEMORY is None:
        return ("memory not initialized", True)
    ok = _MEMORY.forget(args["key"])
    return f"forgot: {args['key']}" if ok else "(key not found)"


# ---------------------------------------------------------------------------
# Package management (npm / pnpm / yarn / bun / pip / cargo / go)
# ---------------------------------------------------------------------------

_PKG_CMDS = {
    "npm":   {"install": "npm install {pkgs}{dev}", "install_all": "npm install"},
    "pnpm":  {"install": "pnpm add {pkgs}{dev}",    "install_all": "pnpm install"},
    "yarn":  {"install": "yarn add {pkgs}{dev}",    "install_all": "yarn install"},
    "bun":   {"install": "bun add {pkgs}{dev}",     "install_all": "bun install"},
    "pip":   {"install": "pip install {pkgs}",      "install_all": "pip install -r requirements.txt"},
    "cargo": {"install": "cargo add {pkgs}",        "install_all": "cargo build"},
    "go":    {"install": "go get {pkgs}",           "install_all": "go mod tidy"},
}


def _detect_js_pm(cwd: str = ".") -> str:
    for lock, pm in (
        ("pnpm-lock.yaml", "pnpm"),
        ("yarn.lock", "yarn"),
        ("bun.lockb", "bun"),
        ("package-lock.json", "npm"),
    ):
        if os.path.exists(os.path.join(cwd, lock)):
            return pm
    return "npm"


@tool(
    "install_packages",
    "Install packages with a package manager. If manager='auto', picks npm/pnpm/yarn/bun from lockfiles. If packages is empty, runs the install-all step (npm install / pip install -r requirements.txt / etc).",
    {
        "type": "object",
        "properties": {
            "manager": {"type": "string", "description": "npm|pnpm|yarn|bun|pip|cargo|go|auto"},
            "packages": {"type": "array", "items": {"type": "string"}},
            "dev": {"type": "boolean", "description": "save as devDependency (npm/pnpm/yarn/bun only)"},
            "cwd": {"type": "string"},
            "timeout": {"type": "integer"},
        },
        "required": ["manager"],
    },
)
def install_packages(args):
    mgr = args.get("manager", "auto")
    cwd = args.get("cwd") or "."
    if mgr == "auto":
        mgr = _detect_js_pm(cwd)
    if mgr not in _PKG_CMDS:
        return (f"unknown package manager: {mgr}", True)

    packages = args.get("packages") or []
    timeout = args.get("timeout", 300)

    if not packages:
        cmd = _PKG_CMDS[mgr]["install_all"]
    else:
        dev_flag = ""
        if args.get("dev"):
            dev_flag = {
                "npm": " --save-dev", "pnpm": " -D", "yarn": " --dev", "bun": " --dev",
            }.get(mgr, "")
        cmd = _PKG_CMDS[mgr]["install"].format(pkgs=" ".join(packages), dev=dev_flag)

    try:
        proc = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return (f"timeout after {timeout}s", True)
    out = f"$ {cmd}\nexit {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
    return (_truncate(out), proc.returncode != 0)


# ---------------------------------------------------------------------------
# Scaffolding — file-generation templates (instant, no network) + npm fallbacks
# ---------------------------------------------------------------------------

def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _scaffold_vite_react(root: Path, name: str):
    """Generate a full Vite + React-TS + Tailwind CSS project without npm create."""
    _write(root / "index.html", f"""\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/vite.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{name}</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
""")
    _write(root / "vite.config.ts", """\
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
})
""")
    _write(root / "tsconfig.json", """\
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "baseUrl": ".",
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["src"]
}
""")
    _write(root / "tsconfig.node.json", """\
{
  "compilerOptions": {
    "composite": true,
    "skipLibCheck": true,
    "module": "ESNext",
    "moduleResolution": "bundler",
    "allowSyntheticDefaultImports": true
  },
  "include": ["vite.config.ts"]
}
""")
    _write(root / "tailwind.config.js", """\
/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
""")
    _write(root / "postcss.config.js", """\
export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
}
""")
    _write(root / "package.json", f"""\
{{
  "name": "{name}",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "scripts": {{
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  }},
  "dependencies": {{
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  }},
  "devDependencies": {{
    "@types/react": "^18.3.1",
    "@types/react-dom": "^18.3.1",
    "@vitejs/plugin-react": "^4.3.1",
    "autoprefixer": "^10.4.20",
    "postcss": "^8.4.47",
    "tailwindcss": "^3.4.14",
    "typescript": "^5.5.3",
    "vite": "^5.4.8"
  }}
}}
""")
    _write(root / "src" / "index.css", """\
@tailwind base;
@tailwind components;
@tailwind utilities;

@layer base {
  :root {
    --background: 0 0% 100%;
    --foreground: 240 10% 3.9%;
    --muted: 240 4.8% 95.9%;
    --muted-foreground: 240 3.8% 46.1%;
    --border: 240 5.9% 90%;
    --accent: 240 4.8% 95.9%;
    --primary: 240 5.9% 10%;
    --primary-foreground: 0 0% 98%;
  }
  .dark {
    --background: 240 10% 3.9%;
    --foreground: 0 0% 98%;
    --muted: 240 3.7% 15.9%;
    --muted-foreground: 240 5% 64.9%;
    --border: 240 3.7% 15.9%;
    --accent: 240 3.7% 15.9%;
    --primary: 0 0% 98%;
    --primary-foreground: 240 5.9% 10%;
  }
  * { @apply border-border; }
  body { @apply bg-background text-foreground antialiased; }
}
""")
    _write(root / "src" / "main.tsx", """\
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
""")
    _write(root / "src" / "App.tsx", """\
export default function App() {
  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center">
      <h1 className="text-4xl font-semibold tracking-tight">Hello from {name}</h1>
    </div>
  )
}
""".replace("{name}", name))
    _write(root / "src" / "lib" / "utils.ts", """\
import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
""")
    _write(root / ".gitignore", "node_modules\ndist\n.env\n.env.local\n")


def _scaffold_vite_vue(root: Path, name: str):
    _write(root / "package.json", f"""\
{{
  "name": "{name}",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "scripts": {{ "dev": "vite", "build": "tsc && vite build", "preview": "vite preview" }},
  "dependencies": {{ "vue": "^3.5.0" }},
  "devDependencies": {{
    "@vitejs/plugin-vue": "^5.1.4",
    "typescript": "^5.5.3",
    "vite": "^5.4.8",
    "vue-tsc": "^2.1.6",
    "tailwindcss": "^3.4.14",
    "autoprefixer": "^10.4.20",
    "postcss": "^8.4.47"
  }}
}}
""")
    _write(root / "vite.config.ts",
           "import { defineConfig } from 'vite'\nimport vue from '@vitejs/plugin-vue'\n\nexport default defineConfig({ plugins: [vue()] })\n")
    _write(root / "tailwind.config.js",
           "export default { content: ['./index.html','./src/**/*.{vue,ts}'], theme: { extend: {} }, plugins: [] }\n")
    _write(root / "postcss.config.js",
           "export default { plugins: { tailwindcss: {}, autoprefixer: {} } }\n")
    _write(root / "index.html",
           f'<!doctype html>\n<html lang="en">\n<head><meta charset="UTF-8"/><title>{name}</title></head>\n<body><div id="app"></div><script type="module" src="/src/main.ts"></script></body>\n</html>\n')
    _write(root / "src" / "main.ts",
           "import { createApp } from 'vue'\nimport './index.css'\nimport App from './App.vue'\ncreateApp(App).mount('#app')\n")
    _write(root / "src" / "index.css",
           "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n")
    _write(root / "src" / "App.vue",
           f'<template>\n  <div class="min-h-screen flex items-center justify-center bg-zinc-950 text-white">\n    <h1 class="text-4xl font-semibold">{name}</h1>\n  </div>\n</template>\n')
    _write(root / ".gitignore", "node_modules\ndist\n")


def _scaffold_python_fastapi(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    (path / "main.py").write_text(
        'from fastapi import FastAPI\n\n'
        'app = FastAPI()\n\n'
        '@app.get("/")\n'
        'def root():\n'
        '    return {"hello": "world"}\n'
    )
    (path / "requirements.txt").write_text("fastapi\nuvicorn[standard]\n")
    (path / "README.md").write_text(
        f"# {path.name}\n\n"
        "```\npip install -r requirements.txt\nuvicorn main:app --reload\n```\n"
    )


def _scaffold_go(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["go", "mod", "init", path.name], cwd=path, capture_output=True, text=True)
    (path / "main.go").write_text(
        'package main\n\nimport "fmt"\n\nfunc main() {\n\tfmt.Println("hello, world")\n}\n'
    )


# Templates handled by npm/npx (network required — slower)
_NPM_SCAFFOLDS = {
    "vite-react-js":  "npm create vite@latest {name} -- --template react",
    "vite-svelte":    "npm create vite@latest {name} -- --template svelte-ts",
    "vite-vanilla":   "npm create vite@latest {name} -- --template vanilla-ts",
    "next":           "npx --yes create-next-app@latest {name} --ts --tailwind --app --eslint --src-dir --use-npm --no-import-alias",
    "astro":          "npm create astro@latest {name} -- --template minimal --typescript strict --install --no-git --skip-houston",
    "remix":          "npx --yes create-remix@latest {name} --template remix-run/remix/templates/remix --no-git-init --install",
    "sveltekit":      "npx --yes sv create {name} --template minimal --types ts --no-add-ons",
    "nuxt":           "npx --yes nuxi@latest init {name} --packageManager npm --no-gitInit",
    "python-uv":      "uv init {name}",
    "python-poetry":  "poetry new {name}",
    "rust":           "cargo new {name}",
}


@tool(
    "scaffold",
    (
        "Scaffold a new project. "
        "Instant (no network): vite-react, vite-vue, python-fastapi, go. "
        "Requires npm/npx (slower): vite-react-js, vite-svelte, vite-vanilla, next, astro, remix, sveltekit, nuxt. "
        "Also: python-uv, python-poetry, rust. "
        "Project is created at <cwd>/<name>. "
        "After scaffolding vite-react or vite-vue, run install_packages to install dependencies."
    ),
    {
        "type": "object",
        "properties": {
            "template": {"type": "string"},
            "name": {"type": "string"},
            "cwd": {"type": "string"},
        },
        "required": ["template", "name"],
    },
)
def scaffold(args):
    template = args["template"]
    name = args["name"]
    cwd = args.get("cwd") or "."
    root = Path(cwd) / name

    if template == "vite-react":
        _scaffold_vite_react(root, name)
        return (
            f"scaffolded vite-react at {root} (instant — no npm create needed)\n"
            f"next step: install_packages(manager='npm', cwd='{root}')"
        )
    if template == "vite-vue":
        _scaffold_vite_vue(root, name)
        return f"scaffolded vite-vue at {root}\nnext step: install_packages(manager='npm', cwd='{root}')"
    if template == "python-fastapi":
        _scaffold_python_fastapi(root)
        return f"scaffolded python-fastapi at {root}"
    if template == "go":
        _scaffold_go(root)
        return f"scaffolded go module at {root}"

    cmd = _NPM_SCAFFOLDS.get(template)
    if not cmd:
        return (f"unknown scaffold template: {template}", True)
    cmd = cmd.format(name=name)

    try:
        proc = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return (f"scaffold timed out after 600s ({template})", True)
    out = f"$ {cmd}\nexit {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
    return (_truncate(out), proc.returncode != 0)


@tool(
    "add_shadcn",
    "Install and/or add shadcn/ui components to a React/Next project. On first use, runs `npx shadcn@latest init` (with Tailwind + Slate defaults). Then adds each listed component with `npx shadcn@latest add <name>`.",
    {
        "type": "object",
        "properties": {
            "components": {"type": "array", "items": {"type": "string"}},
            "cwd": {"type": "string"},
            "init": {"type": "boolean", "description": "force run init before adding"},
        },
        "required": ["components"],
    },
)
def add_shadcn(args):
    cwd = args.get("cwd") or "."
    components = args["components"]
    output_parts = []
    init = args.get("init") or not os.path.exists(os.path.join(cwd, "components.json"))

    if init:
        init_cmd = "npx --yes shadcn@latest init -d"
        try:
            proc = subprocess.run(init_cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            return ("shadcn init timed out", True)
        output_parts.append(f"$ {init_cmd}\nexit {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
        if proc.returncode != 0:
            return ("\n".join(output_parts), True)

    any_failed = False
    for c in components:
        cmd = f"npx --yes shadcn@latest add {c} -y"
        try:
            proc = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            output_parts.append(f"$ {cmd}\n(timed out)")
            any_failed = True
            continue
        output_parts.append(f"$ {cmd}\nexit {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
        if proc.returncode != 0:
            any_failed = True

    return (_truncate("\n\n".join(output_parts)), any_failed)


# ---------------------------------------------------------------------------
# Dev server management (background processes)
# ---------------------------------------------------------------------------

from . import servers as _servers_mod  # noqa: E402


@tool(
    "start_server",
    "Start a long-running dev server (Vite, Next, uvicorn, etc.) in the background. Waits up to `wait_for_url` seconds for a localhost URL to appear in stdout. Returns the server id and URL.",
    {
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "cwd": {"type": "string"},
            "wait_for_url": {"type": "integer", "description": "seconds to wait for a localhost URL (default 20)"},
        },
        "required": ["command"],
    },
)
def start_server(args):
    cmd = args["command"]
    cwd = args.get("cwd") or "."
    wait = args.get("wait_for_url", 20)
    handle = _servers_mod.start_server(cmd, cwd=cwd)
    url = _servers_mod.wait_for_url(handle.id, timeout=wait)
    status = "running" if handle.process.poll() is None else f"exited ({handle.process.returncode})"
    tail = "\n".join(list(handle.logs)[-10:])
    url_line = f"url: {url}" if url else "url: (not detected — check logs)"
    return f"id: {handle.id}\nstatus: {status}\n{url_line}\n--- last 10 log lines ---\n{tail}"


@tool(
    "server_logs",
    "Return the last N lines of a background server's output.",
    {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "n": {"type": "integer"},
        },
        "required": ["id"],
    },
)
def server_logs(args):
    n = args.get("n", 80)
    lines = _servers_mod.tail_logs(args["id"], n=n)
    if not lines:
        return "(no logs or unknown server id)"
    return "\n".join(lines)


@tool(
    "stop_server",
    "Stop a background server by id.",
    {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
    },
)
def stop_server(args):
    ok = _servers_mod.stop_server(args["id"])
    return "stopped" if ok else "(unknown id)"


@tool(
    "list_servers",
    "List running background servers (id, url, uptime, command).",
    {"type": "object", "properties": {}},
)
def list_servers(args):
    rows = []
    for h in _servers_mod.all_servers():
        age = int(time.time() - h.started_at)
        status = "running" if h.process.poll() is None else f"exited({h.process.returncode})"
        rows.append(f"{h.id}  {status:<12}  {h.url or '-':<40}  {age}s  {h.command}")
    return "\n".join(rows) or "(no servers running)"


# ---------------------------------------------------------------------------
# HTTP / browser
# ---------------------------------------------------------------------------

@tool(
    "http_get",
    "HTTP GET a URL and return status + headers + body (body truncated). Useful for sanity-checking an API endpoint or the running dev server.",
    {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "timeout": {"type": "integer"},
        },
        "required": ["url"],
    },
)
def http_get(args):
    import requests
    try:
        r = requests.get(args["url"], timeout=args.get("timeout", 15))
    except Exception as e:
        return (f"request failed: {e}", True)
    body = r.text
    headers = "\n".join(f"{k}: {v}" for k, v in r.headers.items())
    out = f"status: {r.status_code}\n--- headers ---\n{headers}\n--- body ---\n{body}"
    return (_truncate(out, 8000), r.status_code >= 400)


@tool(
    "screenshot",
    "Take a PNG screenshot of a URL and save it to `path`. Uses Playwright if installed. Optional viewport, full_page, and wait_ms (delay before capture for late JS renders).",
    {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "path": {"type": "string"},
            "viewport_width": {"type": "integer"},
            "viewport_height": {"type": "integer"},
            "full_page": {"type": "boolean"},
            "wait_ms": {"type": "integer"},
        },
        "required": ["url", "path"],
    },
)
def screenshot(args):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return (
            "screenshot: playwright not installed. "
            "Run: pip install playwright && python -m playwright install chromium",
            True,
        )

    url = args["url"]
    out_path = args["path"]
    vw = args.get("viewport_width", 1440)
    vh = args.get("viewport_height", 900)
    full_page = args.get("full_page", True)
    wait_ms = args.get("wait_ms", 500)

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": vw, "height": vh})
                page.goto(url, wait_until="networkidle", timeout=30_000)
                page.wait_for_timeout(wait_ms)
                page.screenshot(path=out_path, full_page=full_page)
                title = page.title()
            finally:
                browser.close()
    except Exception as e:
        return (f"screenshot failed: {e}", True)

    size = os.path.getsize(out_path)
    return f"saved {out_path} ({size} bytes) — page title: {title!r}"


@tool(
    "browser_inspect",
    "Load a URL headlessly and return: page title, DOM text snippet, console messages, and any failed network requests. Useful for debugging a running frontend without a visual preview.",
    {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "wait_ms": {"type": "integer"},
        },
        "required": ["url"],
    },
)
def browser_inspect(args):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return (
            "browser_inspect: playwright not installed. "
            "Run: pip install playwright && python -m playwright install chromium",
            True,
        )

    url = args["url"]
    wait_ms = args.get("wait_ms", 500)

    console_msgs: list[str] = []
    failed_requests: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page()
                page.on("console", lambda msg: console_msgs.append(f"[{msg.type}] {msg.text}"))
                page.on("requestfailed", lambda req: failed_requests.append(
                    f"{req.method} {req.url} — {req.failure}"
                ))
                page.on("response", lambda resp: (
                    failed_requests.append(f"{resp.status} {resp.url}")
                    if resp.status >= 400 else None
                ))
                page.goto(url, wait_until="networkidle", timeout=30_000)
                page.wait_for_timeout(wait_ms)
                title = page.title()
                text = page.evaluate("() => document.body.innerText")[:2000]
                html_len = page.evaluate("() => document.documentElement.outerHTML.length")
            finally:
                browser.close()
    except Exception as e:
        return (f"browser_inspect failed: {e}", True)

    out = [
        f"url: {url}",
        f"title: {title!r}",
        f"html size: {html_len} chars",
        "",
        "--- console ---",
        "\n".join(console_msgs) or "(none)",
        "",
        "--- failed / 4xx / 5xx requests ---",
        "\n".join(failed_requests) or "(none)",
        "",
        "--- visible text (first 2000 chars) ---",
        text,
    ]
    return _truncate("\n".join(out), 8000)
