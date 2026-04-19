"""
Background process manager for dev servers.

The agent starts long-running processes (Vite, Next, Rails, etc.) that must keep
running across tool calls. This module tracks them by id, captures stdout/stderr
to ring buffers, auto-detects the local URL from the output, and lets the agent
inspect logs or stop them.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field


_URL_RE = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0)[:/][\w:./\-?=&#]*")


@dataclass
class ServerHandle:
    id: str
    command: str
    cwd: str
    process: subprocess.Popen
    logs: deque = field(default_factory=lambda: deque(maxlen=2000))
    url: str | None = None
    started_at: float = field(default_factory=time.time)
    reader_thread: threading.Thread | None = None


_SERVERS: dict[str, ServerHandle] = {}
_COUNTER = 0


def _next_id(prefix: str = "srv") -> str:
    global _COUNTER
    _COUNTER += 1
    return f"{prefix}{_COUNTER}"


def _reader(handle: ServerHandle):
    assert handle.process.stdout is not None
    for raw in handle.process.stdout:
        try:
            line = raw.decode("utf-8", errors="replace").rstrip()
        except Exception:
            continue
        handle.logs.append(line)
        if handle.url is None:
            m = _URL_RE.search(line)
            if m:
                handle.url = m.group(0).rstrip("/.,")


def start_server(command: str, cwd: str | None = None, env: dict | None = None) -> ServerHandle:
    sid = _next_id()
    cwd = cwd or os.getcwd()

    # On Windows we don't have os.setsid; use CREATE_NEW_PROCESS_GROUP so we can Ctrl-break.
    popen_kwargs = {
        "shell": True,
        "cwd": cwd,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "env": {**os.environ, **(env or {})},
        "bufsize": 0,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(command, **popen_kwargs)
    handle = ServerHandle(id=sid, command=command, cwd=cwd, process=proc)
    t = threading.Thread(target=_reader, args=(handle,), daemon=True)
    t.start()
    handle.reader_thread = t
    _SERVERS[sid] = handle
    return handle


def stop_server(sid: str, timeout: float = 5.0) -> bool:
    handle = _SERVERS.get(sid)
    if not handle:
        return False
    proc = handle.process
    if proc.poll() is not None:
        _SERVERS.pop(sid, None)
        return True
    try:
        if sys.platform == "win32":
            proc.send_signal(signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        proc.terminate()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)
    _SERVERS.pop(sid, None)
    return True


def stop_all():
    for sid in list(_SERVERS):
        try:
            stop_server(sid)
        except Exception:
            pass


def get(sid: str) -> ServerHandle | None:
    return _SERVERS.get(sid)


def all_servers() -> list[ServerHandle]:
    return list(_SERVERS.values())


def tail_logs(sid: str, n: int = 50) -> list[str]:
    h = _SERVERS.get(sid)
    if not h:
        return []
    return list(h.logs)[-n:]


def wait_for_url(sid: str, timeout: float = 20.0) -> str | None:
    """Block until the reader thread captures a localhost URL from stdout, or timeout."""
    h = _SERVERS.get(sid)
    if not h:
        return None
    deadline = time.time() + timeout
    while time.time() < deadline:
        if h.url:
            return h.url
        if h.process.poll() is not None:
            return h.url
        time.sleep(0.2)
    return h.url
