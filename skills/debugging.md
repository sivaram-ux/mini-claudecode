---
name: debugging
description: Systematic debugging approach
triggers: debug, debugging, error, exception, traceback, stacktrace, crash, broken, fails, failing, bug
---

# Debugging

1. **Read the full error.** The first line usually says more than the last. Preserve the traceback.
2. **Reproduce reliably.** Find the smallest command/input that shows the bug.
3. **Bisect.** Did it work at some prior state? `git log`, `git bisect`, or revert-and-test.
4. **Check assumptions explicitly.** Print/log the value you *think* you have. Wrong assumptions hide in "obvious" code.
5. **Read adjacent code.** The bug is rarely where the stack trace points — it's in what set up that state.
6. **Fix the cause, not the symptom.** If a `None` crashes downstream, don't add a guard — find why it's `None`.
7. After fixing: add a regression test so it can't come back quietly.
