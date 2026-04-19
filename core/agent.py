"""
Core agent loop.

Streams responses from the configured provider, executes tool calls as they
arrive, feeds results back, and loops until the model stops calling tools or
a hard cap is reached.
"""

from __future__ import annotations

import json
import signal
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from rich.console import Console

from . import tools as tools_mod
from .context import ContextManager, estimate_tokens
from .memory import Memory
from .permissions import PermissionManager
from .providers import Provider, price_for


MAX_TOOL_CALLS = 50
WARN_AT = 40


@dataclass
class AgentStats:
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    cost_usd: float = 0.0
    tool_history: list[tuple[str, dict]] = field(default_factory=list)


class Agent:
    def __init__(
        self,
        provider: Provider,
        system_prompt: str,
        permissions: PermissionManager,
        memory: Memory,
        console: Console,
        skill_section_fn: Callable[[str], str] | None = None,
    ):
        self.provider = provider
        self.base_system = system_prompt
        self.perms = permissions
        self.mem = memory
        self.console = console
        self.skill_section_fn = skill_section_fn

        self.messages: list[dict] = []
        self.stats = AgentStats()
        self.ctx = ContextManager(limit=provider.context_limit())
        self._interrupted = False

    # ------------------------------------------------------------------
    def _sigint_handler(self, *_):
        self._interrupted = True

    # ------------------------------------------------------------------
    def run_turn(self, user_input: str):
        """Add user input and run the agent loop until the model stops calling tools."""
        self._interrupted = False
        self.messages.append({"role": "user", "content": user_input})

        system = self.base_system
        if self.skill_section_fn:
            extra = self.skill_section_fn(user_input)
            if extra:
                system = f"{self.base_system}\n\n{extra}"

        prev_handler = signal.signal(signal.SIGINT, self._sigint_handler)
        try:
            while True:
                if self._interrupted:
                    self.console.print("[yellow]⚠ interrupted by user[/yellow]")
                    break

                if self.ctx.needs_trim(self.messages):
                    self.messages, note = self.ctx.trim(self.messages)
                    if note:
                        self.console.print(f"[dim yellow]{note}[/dim yellow]")

                tool_schemas = tools_mod.all_schemas()
                events = self.provider.stream(
                    messages=self.messages,
                    tools=tool_schemas,
                    system=system,
                    max_tokens=4096,
                )

                pending_tool_calls: list[dict] = []
                assistant_msg = None
                text_started = False

                # Show an in-place spinner while waiting for the first token from the model.
                thinking = self.console.status(
                    "[dim]thinking…[/dim]", spinner="dots", spinner_style="cyan"
                )
                thinking.start()
                spinner_active = True

                def _stop_spinner():
                    nonlocal spinner_active
                    if spinner_active:
                        thinking.stop()
                        spinner_active = False

                for kind, payload in events:
                    if self._interrupted:
                        _stop_spinner()
                        break
                    if kind == "text":
                        _stop_spinner()
                        if not text_started:
                            text_started = True
                        self.console.print(payload, end="", highlight=False, soft_wrap=True)
                    elif kind == "tool_call":
                        _stop_spinner()
                        if text_started:
                            self.console.print()
                            text_started = False
                        self._print_tool_call(payload)
                        pending_tool_calls.append(payload)
                    elif kind == "usage":
                        self.stats.input_tokens += payload.get("input_tokens", 0)
                        self.stats.output_tokens += payload.get("output_tokens", 0)
                        self.stats.cost_usd = price_for(
                            self.provider.model,
                            self.stats.input_tokens,
                            self.stats.output_tokens,
                        )
                    elif kind == "done":
                        assistant_msg = payload["assistant_message"]
                    elif kind == "error":
                        _stop_spinner()
                        self.console.print(f"\n[red]✗ provider error:[/red] {payload}")
                        self.mem.log_error(payload)
                        return

                _stop_spinner()
                if text_started:
                    self.console.print()

                if assistant_msg is None:
                    self.console.print("[red]✗ no response from provider[/red]")
                    return

                self.messages.append(assistant_msg)

                if not pending_tool_calls:
                    break  # plain answer — done

                # Run tools and append tool_result messages
                for tc in pending_tool_calls:
                    self.stats.tool_calls += 1
                    self.stats.tool_history.append((tc["name"], tc.get("input", {})))

                    if self.stats.tool_calls == WARN_AT:
                        self.console.print(f"[yellow]⚠ {WARN_AT} tool calls used — nearing cap of {MAX_TOOL_CALLS}[/yellow]")
                    if self.stats.tool_calls > MAX_TOOL_CALLS:
                        self.console.print(f"[red]✗ hard cap of {MAX_TOOL_CALLS} tool calls reached — stopping[/red]")
                        self.messages.append({
                            "role": "tool",
                            "tool_use_id": tc["id"],
                            "tool_name": tc["name"],
                            "content": "aborted: tool call cap reached",
                            "is_error": True,
                        })
                        return

                    name = tc["name"]
                    args = tc.get("input", {}) or {}

                    allowed, reason = self.perms.check_tool(name, args)
                    if not allowed:
                        result = f"permission denied: {reason}"
                        is_error = True
                        self.console.print(f"  [red]✗ denied: {reason}[/red]")
                    else:
                        label = self._working_label(name, args)
                        out, is_error = self._run_with_spinner(label, name, args)
                        result = out
                        self._log_to_memory(name, args, out, is_error)
                        self._print_tool_result(is_error, out)

                    self.messages.append({
                        "role": "tool",
                        "tool_use_id": tc["id"],
                        "tool_name": name,
                        "content": result,
                        "is_error": is_error,
                    })

                # loop continues — feed tool results back
        finally:
            signal.signal(signal.SIGINT, prev_handler)

    # ------------------------------------------------------------------
    def _print_tool_call(self, tc: dict):
        args_str = self._short_args(tc.get("input", {}))
        self.console.print(f"[yellow dim]→ {tc['name']}({args_str})[/yellow dim]")

    def _print_tool_result(self, is_error: bool, out: str):
        summary = out.splitlines()[0] if out else ""
        if len(summary) > 120:
            summary = summary[:120] + "…"
        if is_error:
            self.console.print(f"[red dim]✗ {summary}[/red dim]")
        else:
            self.console.print(f"[green dim]✓ {summary}[/green dim]")

    def _run_with_spinner(self, label: str, tool_name: str, args: dict) -> tuple[str, bool]:
        """Run a tool in a background thread while displaying an in-place spinner + elapsed time."""
        result_holder: list = []
        start = time.time()

        def worker():
            result_holder.append(tools_mod.call_tool(tool_name, args))

        t = threading.Thread(target=worker, daemon=True)
        t.start()

        with self.console.status(
            f"[dim]working…[/dim] {label} [dim](0s)[/dim]",
            spinner="dots",
            spinner_style="cyan",
        ) as status:
            while t.is_alive():
                elapsed = int(time.time() - start)
                status.update(f"[dim]working…[/dim] {label} [dim]({elapsed}s)[/dim]")
                t.join(timeout=0.3)

        return result_holder[0] if result_holder else ("(no result)", True)

    @staticmethod
    def _working_label(name: str, args: dict) -> str:
        """Short human-readable status label shown next to the spinner."""
        if name == "scaffold":
            return f"scaffolding {args.get('template','?')} → {args.get('name','?')}"
        if name == "install_packages":
            pkgs = args.get("packages") or []
            mgr = args.get("manager", "auto")
            return f"{mgr} install {' '.join(pkgs) if pkgs else '(all)'}"
        if name == "add_shadcn":
            return f"shadcn add {' '.join(args.get('components', []))}"
        if name == "start_server":
            return f"starting dev server: {args.get('command','')[:50]}"
        if name == "run_command":
            return f"$ {args.get('command','')[:60]}"
        if name == "run_interactive":
            return f"$ {args.get('command','')[:60]} (interactive)"
        if name == "screenshot":
            return f"screenshot of {args.get('url','?')}"
        if name == "browser_inspect":
            return f"inspecting {args.get('url','?')}"
        if name == "http_get":
            return f"GET {args.get('url','?')}"
        if name in ("read_file", "write_file", "edit_file", "create_file", "delete_file"):
            return f"{name}: {args.get('path','?')}"
        if name == "search_files":
            return f"search for {args.get('pattern','?')}"
        return name

    @staticmethod
    def _short_args(args: dict) -> str:
        parts = []
        for k, v in args.items():
            s = json.dumps(v) if not isinstance(v, str) else v
            if len(s) > 60:
                s = s[:57] + "..."
            parts.append(f"{k}={s!r}" if isinstance(v, str) else f"{k}={s}")
        return ", ".join(parts)

    def _log_to_memory(self, name: str, args: dict, out: str, is_error: bool):
        if name == "read_file":
            self.mem.log_read(args.get("path", ""))
        elif name in ("write_file", "edit_file", "create_file"):
            self.mem.log_write(args.get("path", ""))
        elif name in ("run_command", "run_interactive"):
            m = out.splitlines()[0] if out else ""
            code = 0
            if m.startswith("exit "):
                try:
                    code = int(m.split()[1])
                except (ValueError, IndexError):
                    code = -1
            self.mem.log_command(args.get("command", ""), code)
        if is_error:
            self.mem.log_error(f"{name}: {out[:200]}")
