---
name: python
description: Python coding conventions and common patterns
triggers: python, py, pip, venv, pytest, django, flask, fastapi, asyncio
---

# Python

- Prefer `pathlib.Path` over `os.path` for new code.
- Use f-strings, not `%` or `.format`.
- Type hints on public APIs. Use `from __future__ import annotations` for forward refs.
- Virtual envs: `python -m venv .venv` then activate. Never pip-install globally.
- Testing: pytest. Run `pytest -q` to keep output tight. Prefer `tmp_path` over `/tmp`.
- Imports: stdlib, third-party, local — with one blank line between groups.
- Catch specific exceptions, not bare `except:`.
- Don't swallow exceptions silently — at minimum, log them.
- For CLI tools, use `argparse` or `click`; keep `if __name__ == "__main__":` thin.
