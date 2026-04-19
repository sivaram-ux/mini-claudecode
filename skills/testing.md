---
name: testing
description: Writing and running tests
triggers: test, tests, testing, pytest, jest, vitest, mocha, spec, assert, coverage
---

# Testing

- Detect the framework first: `pytest.ini`/`pyproject.toml` for Python, `package.json` scripts for JS.
- Run the existing suite before making changes — establish a green baseline.
- New test files follow the project's existing layout (`tests/`, `__tests__/`, colocated `*.test.ts`).
- Test names describe behavior, not implementation: `test_user_can_log_in` not `test_method_foo`.
- One assertion-cluster per test. Arrange / act / assert.
- Mock at boundaries (network, clock, filesystem) — never mock internal functions.
- After changes, run the full suite again. Don't declare "done" while tests are red.
- If a test fails intermittently, fix the flake — don't retry-loop around it.
