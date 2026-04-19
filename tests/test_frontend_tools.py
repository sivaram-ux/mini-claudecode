"""Tests for the new frontend-focused tools: package detection, outline langs, servers."""

from pathlib import Path
import time

import pytest

from core import tools as T
from core import servers as S
from core.memory import Memory


@pytest.fixture(autouse=True)
def _bind_mem():
    T.bind_memory(Memory())


# ---------------------------------------------------------------------------
# Outline — multi-language
# ---------------------------------------------------------------------------

def test_outline_tsx(chdir_tmp):
    Path("Hero.tsx").write_text(
        'import { Button } from "./Button"\n'
        'import { motion } from "framer-motion"\n\n'
        'export interface HeroProps { title: string }\n\n'
        'export function Hero({ title }: HeroProps) {\n'
        '  return <h1>{title}</h1>\n'
        '}\n\n'
        'export const Cta = ({ label }: { label: string }) => <button>{label}</button>\n'
        'export function useAuth() { return null }\n'
    )
    out, _ = T.call_tool("get_outline", {"path": "Hero.tsx"})
    assert "[import]" in out
    assert "Hero" in out
    assert "HeroProps" in out
    assert "Cta" in out
    assert "useAuth" in out


def test_outline_css(chdir_tmp):
    Path("app.css").write_text(
        "@import 'tailwindcss';\n"
        ":root { --c: red; }\n"
        ".btn { color: red; }\n"
        "#header { padding: 1rem; }\n"
        "@media (min-width: 768px) { .btn { color: blue; } }\n"
    )
    out, _ = T.call_tool("get_outline", {"path": "app.css"})
    assert "@import" in out or "[import]" in out
    assert ".btn" in out
    assert "[at-rule]" in out


def test_outline_go(chdir_tmp):
    Path("main.go").write_text(
        'package main\n\n'
        'import "fmt"\n\n'
        'type Server struct { port int }\n\n'
        'func main() { fmt.Println("hi") }\n'
        'func (s *Server) Start() error { return nil }\n'
    )
    out, _ = T.call_tool("get_outline", {"path": "main.go"})
    assert "Server" in out
    assert "main" in out
    assert "Start" in out


def test_outline_rust(chdir_tmp):
    Path("lib.rs").write_text(
        "use std::io;\n\n"
        "pub struct User { name: String }\n\n"
        "pub trait Greet { fn greet(&self); }\n\n"
        "impl Greet for User {\n"
        "    fn greet(&self) { println!(\"hi\"); }\n"
        "}\n"
    )
    out, _ = T.call_tool("get_outline", {"path": "lib.rs"})
    assert "User" in out
    assert "Greet" in out
    assert "impl" in out


def test_outline_vue(chdir_tmp):
    Path("App.vue").write_text(
        "<template>\n  <div><Header /></div>\n</template>\n"
        "<script setup lang='ts'>\nimport Header from './Header.vue'\n</script>\n"
        "<style scoped>\n.app { padding: 1rem; }\n</style>\n"
    )
    out, _ = T.call_tool("get_outline", {"path": "App.vue"})
    assert "template" in out.lower()
    assert "script" in out.lower()


# ---------------------------------------------------------------------------
# find_function across languages
# ---------------------------------------------------------------------------

def test_find_function_in_tsx(chdir_tmp):
    Path("Card.tsx").write_text("export function Card() { return null }\n")
    out, _ = T.call_tool("find_function", {"name": "Card", "directory": "."})
    assert "Card.tsx" in out


def test_find_function_in_rust(chdir_tmp):
    Path("lib.rs").write_text("pub fn compute() -> i32 { 42 }\n")
    out, _ = T.call_tool("find_function", {"name": "compute", "directory": "."})
    assert "lib.rs" in out


def test_find_function_in_go(chdir_tmp):
    Path("main.go").write_text("package main\n\nfunc Start() {}\n")
    out, _ = T.call_tool("find_function", {"name": "Start", "directory": "."})
    assert "main.go" in out


# ---------------------------------------------------------------------------
# Package manager detection
# ---------------------------------------------------------------------------

def test_detect_pnpm(chdir_tmp):
    Path("pnpm-lock.yaml").write_text("")
    assert T._detect_js_pm(".") == "pnpm"


def test_detect_yarn(chdir_tmp):
    Path("yarn.lock").write_text("")
    assert T._detect_js_pm(".") == "yarn"


def test_detect_npm_fallback(chdir_tmp):
    assert T._detect_js_pm(".") == "npm"


# ---------------------------------------------------------------------------
# Scaffolding non-network templates
# ---------------------------------------------------------------------------

def test_scaffold_python_fastapi(chdir_tmp):
    out, err = T.call_tool("scaffold", {"template": "python-fastapi", "name": "api"})
    assert not err
    assert Path("api/main.py").exists()
    assert Path("api/requirements.txt").exists()
    assert "fastapi" in Path("api/requirements.txt").read_text()


def test_scaffold_unknown(chdir_tmp):
    out, err = T.call_tool("scaffold", {"template": "nope", "name": "x"})
    assert err


# ---------------------------------------------------------------------------
# Background servers
# ---------------------------------------------------------------------------

def test_server_start_and_stop():
    import sys
    # a tiny script that prints a "url" then sleeps
    cmd = (
        sys.executable + ' -u -c "import time; '
        'print(\\"Local:   http://localhost:51234/\\", flush=True); '
        'time.sleep(30)"'
    )
    out, err = T.call_tool("start_server", {"command": cmd, "wait_for_url": 5})
    assert not err
    assert "http://localhost:51234" in out
    # extract id
    sid = out.splitlines()[0].split(":")[1].strip()
    # list
    out2, _ = T.call_tool("list_servers", {})
    assert sid in out2
    # logs
    out3, _ = T.call_tool("server_logs", {"id": sid, "n": 5})
    assert "localhost:51234" in out3
    # stop
    out4, _ = T.call_tool("stop_server", {"id": sid})
    assert "stopped" in out4


def test_stop_unknown_server():
    out, _ = T.call_tool("stop_server", {"id": "nope"})
    assert "unknown" in out.lower()
