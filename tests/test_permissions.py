from core.permissions import PermissionManager


def test_auto_allows_everything():
    p = PermissionManager("auto")
    assert p.check_tool("run_command", {"command": "rm -rf /"}) == (True, None)


def test_readonly_blocks_writes():
    p = PermissionManager("readonly")
    ok, _ = p.check_tool("write_file", {"path": "x", "content": ""})
    assert ok is False


def test_readonly_allows_reads():
    p = PermissionManager("readonly")
    ok, _ = p.check_tool("read_file", {"path": "x"})
    assert ok is True


def test_risky_command_detection():
    p = PermissionManager("auto")
    assert p.is_risky_command("rm -rf foo")
    assert p.is_risky_command("sudo apt install curl")
    assert p.is_risky_command("git commit -m 'x'")
    assert not p.is_risky_command("python -V")
