"""
mycode — a full-featured autonomous coding agent.

Entry point:
    python -m mycode      (from the parent dir)
    python main.py        (from inside the project)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv, set_key
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from core.agent import Agent
from core.memory import Memory, load_mycode_md
from core.permissions import PermissionManager
from core.providers import make_provider, OPENAI_COMPAT_DEFAULTS
from core.skills import load_skills, match_skills, render_skill_section
from core import tools as tools_mod
from core import servers as servers_mod


console = Console()


SUPPORTED_PROVIDERS = [
    ("anthropic", "claude-opus-4-7", "ANTHROPIC_API_KEY"),
    ("openai", "gpt-4o", "OPENAI_API_KEY"),
    ("groq", "llama-3.3-70b-versatile", "GROQ_API_KEY"),
    ("openrouter", "anthropic/claude-3.5-sonnet", "OPENROUTER_API_KEY"),
    ("gemini", "gemini-1.5-pro", "GEMINI_API_KEY"),
    ("ollama", "llama3.1", None),
]


# ---------------------------------------------------------------------------
# First-run wizard
# ---------------------------------------------------------------------------

def first_run_wizard(env_path: Path) -> dict:
    console.print(Panel.fit(
        "[bold]welcome to mycode[/bold]\n\n"
        "No .env found. Let's configure your provider.",
        border_style="cyan",
    ))
    console.print()
    for i, (p, default_model, _) in enumerate(SUPPORTED_PROVIDERS, 1):
        console.print(f"  [cyan]{i}[/cyan]. {p}  [dim](default model: {default_model})[/dim]")
    console.print()

    choice = Prompt.ask("Pick a provider", choices=[str(i) for i in range(1, len(SUPPORTED_PROVIDERS) + 1)], default="1")
    provider, default_model, _ = SUPPORTED_PROVIDERS[int(choice) - 1]

    model = Prompt.ask("Model", default=default_model)

    api_key = ""
    if provider != "ollama":
        api_key = Prompt.ask(f"{provider.upper()}_API_KEY", password=True)

    base_url = ""
    if provider == "ollama":
        base_url = Prompt.ask("Ollama base URL", default="http://localhost:11434")

    env_path.write_text(
        f"PROVIDER={provider}\n"
        f"MODEL={model}\n"
        f"API_KEY={api_key}\n"
        f"BASE_URL={base_url}\n"
        f"TRUST_MODE=ask\n",
        encoding="utf-8",
    )
    console.print(f"\n[green]✓ wrote {env_path}[/green]\n")
    return {"PROVIDER": provider, "MODEL": model, "API_KEY": api_key, "BASE_URL": base_url, "TRUST_MODE": "ask"}


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

def configure() -> dict:
    env_path = Path(".env")
    if not env_path.exists():
        cfg = first_run_wizard(env_path)
    else:
        load_dotenv(env_path)
        cfg = {
            "PROVIDER": os.getenv("PROVIDER", "anthropic"),
            "MODEL": os.getenv("MODEL", "claude-opus-4-7"),
            "API_KEY": os.getenv("API_KEY", ""),
            "BASE_URL": os.getenv("BASE_URL", ""),
            "TRUST_MODE": os.getenv("TRUST_MODE", "ask"),
        }
    return cfg


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

def render_header(provider_name: str, model: str, stats) -> str:
    return (
        f"[bold cyan]◆ mycode[/bold cyan]  │  "
        f"provider: [green]{provider_name}[/green]  │  "
        f"model: [green]{model}[/green]  │  "
        f"tokens: [yellow]{stats.input_tokens + stats.output_tokens}[/yellow]  │  "
        f"cost: [yellow]${stats.cost_usd:.4f}[/yellow]"
    )


# ---------------------------------------------------------------------------
# REPL commands
# ---------------------------------------------------------------------------

HELP_TEXT = """
[bold]REPL commands[/bold]

  /help         show this message
  /memory       show session + persistent memory
  /skills       list loaded skills and toggle
  /history      show tool-call history for this session
  /cost         show token usage and estimated cost
  /servers      list background dev servers; /servers stop [id] to kill
  /clear        clear conversation, keep memory
  /model        show current provider and model
  /exit         quit (also: /quit, Ctrl+D)

Anything else is sent to the agent.
"""


def cmd_memory(mem: Memory):
    console.print(Panel(mem.summary() or "(empty)", title="memory", border_style="cyan"))
    if mem.persistent:
        console.print("[bold]persistent facts[/bold]")
        for k, v in mem.persistent.items():
            console.print(f"  [cyan]{k}[/cyan] = {v}")


def cmd_skills(skills):
    if not skills:
        console.print("[dim](no skills loaded)[/dim]")
        return
    for s in skills:
        mark = "[green]●[/green]" if s.enabled else "[dim]○[/dim]"
        console.print(f"  {mark} [bold]{s.name}[/bold] — {s.description}")
        console.print(f"      triggers: {', '.join(s.triggers)}")
    console.print("\nToggle: type /skills <name> to enable/disable")


def cmd_history(stats):
    if not stats.tool_history:
        console.print("[dim](no tool calls yet)[/dim]")
        return
    for i, (name, args) in enumerate(stats.tool_history, 1):
        preview = ", ".join(f"{k}={str(v)[:40]}" for k, v in (args or {}).items())
        console.print(f"  [cyan]{i:>3}[/cyan]. {name}({preview})")


def cmd_cost(stats, model):
    console.print(f"input:  {stats.input_tokens:,} tokens")
    console.print(f"output: {stats.output_tokens:,} tokens")
    console.print(f"cost:   ${stats.cost_usd:.4f}")
    console.print(f"tool calls: {stats.tool_calls}")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    cfg = configure()

    try:
        provider = make_provider(
            cfg["PROVIDER"],
            cfg["MODEL"],
            cfg["API_KEY"] or None,
            cfg["BASE_URL"] or None,
        )
    except Exception as e:
        console.print(f"[red]failed to initialize provider:[/red] {e}")
        sys.exit(1)

    mem = Memory()
    tools_mod.bind_memory(mem)

    perms = PermissionManager(cfg["TRUST_MODE"])
    skills = load_skills("skills")

    mycode_md = load_mycode_md()
    base_system = "You are mycode, an expert autonomous coding agent."
    if mycode_md:
        base_system += "\n\n" + mycode_md

    def skill_fn(query: str) -> str:
        active = match_skills(skills, query, top_k=2)
        return render_skill_section(active)

    agent = Agent(
        provider=provider,
        system_prompt=base_system,
        permissions=perms,
        memory=mem,
        console=console,
        skill_section_fn=skill_fn,
    )

    console.print()
    console.print(render_header(provider.name, provider.model, agent.stats))
    console.print(f"[dim]trust mode: {perms.trust_mode}  │  skills: {len(skills)}  │  MYCODE.md: {'yes' if mycode_md else 'no'}[/dim]")
    console.print("[dim]type /help for commands, /exit to quit[/dim]\n")

    while True:
        try:
            user_input = Prompt.ask("[bold cyan]›[/bold cyan]").strip()
        except (EOFError, KeyboardInterrupt):
            servers_mod.stop_all()
            console.print("\n[dim]bye[/dim]")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            # new: /servers to list/stop background dev servers
            if user_input.rstrip().split()[0] == "/servers":
                parts2 = user_input.split()
                if len(parts2) >= 2 and parts2[1] == "stop":
                    if len(parts2) >= 3:
                        ok = servers_mod.stop_server(parts2[2])
                        console.print("stopped" if ok else "unknown id")
                    else:
                        servers_mod.stop_all()
                        console.print("stopped all servers")
                else:
                    rows = servers_mod.all_servers()
                    if not rows:
                        console.print("[dim](no servers running)[/dim]")
                    for h in rows:
                        status = "running" if h.process.poll() is None else f"exited({h.process.returncode})"
                        console.print(f"  [cyan]{h.id}[/cyan]  {status}  {h.url or '-'}  {h.command}")
                continue
            parts = user_input.split(maxsplit=1)
            cmd = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            if cmd in ("/exit", "/quit"):
                servers_mod.stop_all()
                console.print("[dim]bye[/dim]")
                break
            elif cmd == "/help":
                console.print(HELP_TEXT)
            elif cmd == "/memory":
                cmd_memory(mem)
            elif cmd == "/skills":
                if rest:
                    for s in skills:
                        if s.name == rest.strip():
                            s.enabled = not s.enabled
                            console.print(f"  {s.name}: {'enabled' if s.enabled else 'disabled'}")
                            break
                    else:
                        console.print(f"  no skill named {rest!r}")
                else:
                    cmd_skills(skills)
            elif cmd == "/history":
                cmd_history(agent.stats)
            elif cmd == "/cost":
                cmd_cost(agent.stats, provider.model)
            elif cmd == "/clear":
                agent.messages.clear()
                console.print("[dim]conversation cleared[/dim]")
            elif cmd == "/model":
                console.print(render_header(provider.name, provider.model, agent.stats))
            else:
                console.print(f"[yellow]unknown command: {cmd}[/yellow]")
            continue

        console.rule(style="dim")
        agent.run_turn(user_input)
        console.rule(style="dim")
        console.print(render_header(provider.name, provider.model, agent.stats))


if __name__ == "__main__":
    main()
