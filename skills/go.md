---
name: go
description: Go idioms and conventions
triggers: go, golang, goroutine, chan, err, gomod, gofmt
---

# Go

- Run `gofmt` / `goimports` after edits. Non-negotiable — formatting is part of the language spec.
- Error handling: check every `err`. Never `_ = err`. Wrap with `fmt.Errorf("doing X: %w", err)` to preserve the chain.
- Interfaces are **consumer-defined**. Declare them where they're used, not where the implementation lives.
- Keep interfaces small (1–3 methods). Big interfaces are code smell.
- No generics where a concrete type works. Use generics for containers/pipelines only.
- Goroutines: every goroutine needs a clear termination signal. Leaking goroutines = bugs.
- `context.Context` is the first parameter of any function that does I/O or can be cancelled.
- Test with the stdlib `testing` package + `testify/assert` if the project uses it. Table-driven tests for multi-case coverage.
- Dependency: `go mod tidy` after adding imports. Commit `go.sum`.
- No unused imports or variables — the compiler enforces this.
