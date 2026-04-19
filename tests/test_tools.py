"""Unit tests for every tool in core/tools.py."""

from pathlib import Path

import pytest

from core import tools as T
from core.memory import Memory


@pytest.fixture(autouse=True)
def _bind_mem():
    T.bind_memory(Memory())


# ---------------------------------------------------------------------------
# file ops
# ---------------------------------------------------------------------------

def test_create_read_write(chdir_tmp):
    out, err = T.call_tool("create_file", {"path": "a.txt", "content": "hello\nworld\n"})
    assert not err
    assert "created" in out

    out, err = T.call_tool("read_file", {"path": "a.txt"})
    assert not err
    assert "hello" in out and "world" in out

    out, err = T.call_tool("write_file", {"path": "a.txt", "content": "x\n"})
    assert not err
    assert "overwrote" in out


def test_create_rejects_existing(chdir_tmp):
    T.call_tool("create_file", {"path": "a.txt", "content": "hi"})
    out, err = T.call_tool("create_file", {"path": "a.txt", "content": "other"})
    assert err


def test_read_line_range(chdir_tmp):
    Path("n.txt").write_text("\n".join(f"line{i}" for i in range(1, 11)))
    out, err = T.call_tool("read_file", {"path": "n.txt", "start_line": 3, "end_line": 5})
    assert not err
    assert "line3" in out and "line5" in out and "line6" not in out


def test_edit_file_unique(chdir_tmp):
    Path("a.py").write_text("x = 1\ny = 2\n")
    out, err = T.call_tool("edit_file", {"path": "a.py", "old_str": "x = 1", "new_str": "x = 42"})
    assert not err
    assert "x = 42" in Path("a.py").read_text()


def test_edit_file_ambiguous(chdir_tmp):
    Path("a.py").write_text("x = 1\nx = 1\n")
    out, err = T.call_tool("edit_file", {"path": "a.py", "old_str": "x = 1", "new_str": "x = 2"})
    assert err
    assert "appears" in out


def test_edit_file_missing(chdir_tmp):
    Path("a.py").write_text("x = 1\n")
    out, err = T.call_tool("edit_file", {"path": "a.py", "old_str": "NOPE", "new_str": "x"})
    assert err


def test_delete_goes_to_trash(chdir_tmp):
    Path("gone.txt").write_text("bye")
    out, err = T.call_tool("delete_file", {"path": "gone.txt"})
    assert not err
    assert not Path("gone.txt").exists()
    trash = list(Path(".mycode/trash").iterdir())
    assert len(trash) == 1


def test_rename(chdir_tmp):
    Path("a.txt").write_text("hi")
    out, err = T.call_tool("rename_file", {"old_path": "a.txt", "new_path": "b/c.txt"})
    assert not err
    assert Path("b/c.txt").exists()


def test_list_files(chdir_tmp):
    Path("a.py").write_text("")
    Path("b.txt").write_text("")
    out, _ = T.call_tool("list_files", {"directory": ".", "pattern": "*.py"})
    assert "a.py" in out and "b.txt" not in out


def test_directory_tree(chdir_tmp):
    Path("pkg").mkdir()
    Path("pkg/__init__.py").write_text("")
    out, _ = T.call_tool("directory_tree", {"path": "."})
    assert "pkg" in out


# ---------------------------------------------------------------------------
# shell
# ---------------------------------------------------------------------------

def test_run_command_success(chdir_tmp):
    out, err = T.call_tool("run_command", {"command": "python -c \"print(1+1)\""})
    assert not err
    assert "2" in out


def test_run_command_failure(chdir_tmp):
    out, err = T.call_tool("run_command", {"command": "python -c \"import sys; sys.exit(3)\""})
    assert err
    assert "exit 3" in out


def test_which():
    out, _ = T.call_tool("which", {"binary": "python"})
    assert out and out != "not found"


def test_cwd(chdir_tmp):
    out, _ = T.call_tool("get_cwd", {})
    assert str(chdir_tmp) in out


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------

def test_search_files(chdir_tmp):
    Path("a.py").write_text("def hello():\n    pass\n")
    Path("b.py").write_text("def world():\n    pass\n")
    out, _ = T.call_tool("search_files", {"pattern": "def ", "directory": "."})
    assert "a.py" in out and "b.py" in out


def test_search_replace_all(chdir_tmp):
    Path("a.py").write_text("old\nold\n")
    Path("b.py").write_text("old\n")
    out, _ = T.call_tool("search_replace_all", {
        "pattern": "old", "replacement": "new", "directory": ".", "file_glob": "*.py",
    })
    assert "a.py" in out and "b.py" in out
    assert "new" in Path("a.py").read_text()


def test_find_function(chdir_tmp):
    Path("a.py").write_text("def foo():\n    pass\n")
    out, _ = T.call_tool("find_function", {"name": "foo", "directory": "."})
    assert "a.py" in out


# ---------------------------------------------------------------------------
# code analysis
# ---------------------------------------------------------------------------

def test_get_outline_py(chdir_tmp):
    Path("a.py").write_text(
        "import os\n\n"
        "class Foo:\n"
        "    def bar(self, x):\n        return x\n\n"
        "def baz():\n    pass\n"
    )
    out, _ = T.call_tool("get_outline", {"path": "a.py"})
    assert "class Foo" in out
    assert "def bar" in out
    assert "def baz" in out


def test_get_function_py(chdir_tmp):
    Path("a.py").write_text("def foo():\n    return 42\n\ndef bar():\n    return 1\n")
    out, _ = T.call_tool("get_function", {"path": "a.py", "function_name": "foo"})
    assert "return 42" in out
    assert "return 1" not in out


# ---------------------------------------------------------------------------
# memory
# ---------------------------------------------------------------------------

def test_memory_tools(chdir_tmp):
    out, _ = T.call_tool("remember", {"key": "foo", "value": "bar"})
    assert "foo" in out
    out, _ = T.call_tool("recall", {"query": "foo"})
    assert "bar" in out
    out, _ = T.call_tool("forget", {"key": "foo"})
    assert "forgot" in out
