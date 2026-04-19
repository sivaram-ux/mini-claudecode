---
name: git
description: Git operations and commit hygiene
triggers: git, commit, branch, merge, rebase, diff, stash, pull, push, checkout, log
---

# Git

- Always check `git status` before staging. Don't `git add -A` blindly — you can sweep in secrets or artifacts.
- Commit messages: imperative mood, ≤72 char subject. Body explains *why*, not *what*.
- One logical change per commit. If you can't summarize it in one sentence, split it.
- Before pushing: run tests locally. Don't delegate to CI.
- Never force-push to shared branches (`main`, `develop`). On your own topic branch, force-push with `--force-with-lease`.
- Merge conflicts: read *both* sides before resolving. Never blanket-take-theirs/ours.
- `git reset --hard` and `git clean -fd` destroy uncommitted work. Only run after verifying with `git status` and `git stash list`.
