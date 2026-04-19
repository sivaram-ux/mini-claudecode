from pathlib import Path

from core.memory import Memory, load_mycode_md


def test_persist_roundtrip(chdir_tmp):
    m = Memory()
    m.remember("k", "v")
    m2 = Memory()
    assert m2.persistent.get("k") == "v"
    assert "k" in m2.recall("k")
    assert m2.forget("k")
    assert not m2.forget("k")


def test_session_logs():
    m = Memory()
    m.log_read("a.py")
    m.log_command("ls", 0)
    s = m.summary()
    assert "files read" in s
    assert "commands run" in s


def test_mycode_md_walks_up(chdir_tmp):
    (chdir_tmp / "MYCODE.md").write_text("# project instructions\nbe nice")
    sub = chdir_tmp / "sub"
    sub.mkdir()
    text = load_mycode_md(sub)
    assert "be nice" in text
