# mycode

A full-featured autonomous coding agent. Feels like Claude Code — works with **any** LLM provider.

```
◆ mycode  │  provider: groq  │  model: llama-3.3-70b-versatile  │  tokens: 0  │  cost: $0.00
```

## Features

- **Multi-provider.** Anthropic, OpenAI, Groq, OpenRouter, Together, Mistral, DeepSeek, Gemini, Ollama — or any OpenAI-compatible endpoint.
- **Unified tool calling.** Native tool_use for Anthropic, function calling for OpenAI/Groq/OpenRouter, function_declarations for Gemini, XML-tagged parsing for Ollama.
- **Streaming** — tokens appear as they arrive; tool calls execute mid-response.
- **37 tools** — file ops, shell, search, multi-language code analysis, git, memory, **package managers, project scaffolding, background dev servers, browser screenshots & inspection**.
- **Lovable-grade frontend mode** — scaffolds Vite/Next/Astro/SvelteKit/Nuxt/Remix projects, installs shadcn/ui components, runs dev servers in the background, captures screenshots + console + network to iterate on UI visually.
- **Multi-language code analysis** — `get_outline` covers Python (AST), TS/TSX/JSX/JS, Vue, Svelte, Astro, Go, Rust, Java, Kotlin, Ruby, PHP, C/C++, CSS/SCSS, HTML, JSON, YAML, TOML, SQL, Markdown.
- **Permissions layer** — ask / auto / readonly. Shows diffs before overwriting files, confirms risky shell commands.
- **Soft-delete.** `delete_file` moves to `.mycode/trash/` — never hard-deletes.
- **Session + persistent memory.** `.mycode/memory.json` survives across runs.
- **MYCODE.md** support — walks up from cwd like Claude Code's `CLAUDE.md`.
- **Skills system** — 10+ built-in skills (design, react, nextjs, tailwind, shadcn, frontend, typescript, python, go, rust, testing, debugging, git) auto-matched to the user query.
- **Context manager** — summarizes old tool output when approaching the window limit. Tells you when it does.
- **Hard cap** of 50 tool calls per task (warn at 40).

## Install

```bash
pip install -r requirements.txt
```

## Setup

First launch runs an interactive wizard if no `.env` exists. Or copy `.env.example`:

```bash
cp .env.example .env
# edit .env
```

### Provider examples

**Anthropic**
```
PROVIDER=anthropic
MODEL=claude-opus-4-7
API_KEY=sk-ant-...
```

**Groq** (fast, cheap, free tier)
```
PROVIDER=groq
MODEL=llama-3.3-70b-versatile
API_KEY=gsk_...
```

**OpenAI**
```
PROVIDER=openai
MODEL=gpt-4o
API_KEY=sk-...
```

**OpenRouter** (one key, hundreds of models)
```
PROVIDER=openrouter
MODEL=anthropic/claude-3.5-sonnet
API_KEY=sk-or-...
```

**Gemini**
```
PROVIDER=gemini
MODEL=gemini-1.5-pro
API_KEY=AI...
```

**Ollama** (local, no key needed)
```
PROVIDER=ollama
MODEL=llama3.1
BASE_URL=http://localhost:11434
```

**Any OpenAI-compatible endpoint** — set `PROVIDER=openai` and override `BASE_URL`:
```
PROVIDER=openai
MODEL=my-model
API_KEY=...
BASE_URL=https://my-endpoint/v1
```

## Run

```bash
python main.py
```

## REPL commands

| command | what it does |
|---|---|
| `/help` | show commands |
| `/memory` | session + persistent memory summary |
| `/skills` | list loaded skills; `/skills NAME` to toggle |
| `/history` | tool-call history for this session |
| `/cost` | token usage and estimated cost |
| `/servers` | list background dev servers; `/servers stop [id]` kills one (or all) |
| `/clear` | clear conversation, keep memory |
| `/model` | show current provider and model |
| `/exit` | quit |

## Trust modes

Set `TRUST_MODE` in `.env`:

- `ask` — ask before overwrite, delete, risky shell commands (default)
- `auto` — run everything without asking
- `readonly` — only read operations allowed

## MYCODE.md

Agent self-instructions, like Claude Code's `CLAUDE.md`. Loaded on startup:

1. `~/.mycode/MYCODE.md` — global
2. Every `MYCODE.md` from the filesystem root down to cwd — closest wins

## Tools

**files** — `read_file`, `write_file`, `edit_file`, `create_file`, `delete_file`, `rename_file`, `list_files`, `directory_tree`

**shell** — `run_command`, `run_interactive`, `which`, `get_env`, `set_cwd`, `get_cwd`

**search** — `search_files`, `search_replace_all`, `find_function`

**code analysis** — `get_outline` (20+ languages), `get_function`

**packages & scaffolding** — `install_packages` (npm/pnpm/yarn/bun/pip/cargo/go, auto-detect), `scaffold` (vite-react / vite-vue / vite-svelte / next / astro / remix / sveltekit / nuxt / python-fastapi / python-uv / python-poetry / rust / go), `add_shadcn`

**dev servers** — `start_server` (background), `server_logs`, `stop_server`, `list_servers`

**browser & HTTP** — `http_get`, `screenshot` (Playwright), `browser_inspect` (title, console errors, failed requests, visible text)

**git** — `git_status`, `git_diff`, `git_log`, `git_add`, `git_commit`

**memory** — `remember`, `recall`, `forget`

## Building frontends (Lovable-grade)

mycode scaffolds real apps, installs shadcn/ui, runs them, and iterates visually:

```
› build me a pricing page for a startup called Linear

→ scaffold(template="vite-react", name="linear-pricing")
→ install_packages(packages=["tailwindcss", "postcss", "autoprefixer", ...], dev=true)
→ add_shadcn(components=["button", "card", "badge", "switch"])
→ write_file("src/App.tsx", ...)
→ start_server(command="npm run dev")              ✓ url: http://localhost:5173
→ screenshot(url=..., path=".mycode/preview.png")   ✓ saved
→ browser_inspect(url=...)                          ✓ no console errors
```

The `design`, `react`, `nextjs`, `tailwind`, `shadcn`, and `frontend` skills bake in strong opinions about spacing, typography, color, and component choice so the output looks like Linear or Vercel — not a default scaffolded page.

Optional dependency for screenshots:

```bash
pip install playwright && python -m playwright install chromium
```

## Tests

```bash
pytest -q
```

32 tests covering every tool, the skills matcher, permissions, context trimming, and memory persistence.

## Project layout

```
mycode/
├── main.py                  entry point + REPL
├── core/
│   ├── agent.py             agent loop (streaming, tool execution, caps)
│   ├── providers.py         Anthropic, OpenAI-compat, Gemini, Ollama
│   ├── tools.py             37 tools + registry
│   ├── servers.py           background dev-server manager
│   ├── memory.py            session + persistent memory
│   ├── skills.py            *.md loader + keyword matcher
│   ├── context.py           token-budget summarizer
│   └── permissions.py       ask / auto / readonly
├── skills/
│   ├── design.md        ← opinionated visual design rules
│   ├── frontend.md      ← end-to-end frontend workflow
│   ├── react.md
│   ├── nextjs.md
│   ├── tailwind.md
│   ├── shadcn.md
│   ├── typescript.md
│   ├── javascript.md
│   ├── python.md
│   ├── go.md
│   ├── rust.md
│   ├── testing.md
│   ├── debugging.md
│   └── git.md
├── MYCODE.md                agent self-instructions
├── tests/
├── .env.example
└── requirements.txt
```
