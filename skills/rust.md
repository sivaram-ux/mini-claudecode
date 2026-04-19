---
name: rust
description: Rust idioms — ownership, errors, crates
triggers: rust, cargo, crate, trait, borrow, lifetime, ownership, result, option
---

# Rust

- `cargo fmt` and `cargo clippy -- -D warnings` before declaring done.
- Errors: **`thiserror`** for library error types, **`anyhow`** for application code. Don't invent your own error enum if `thiserror` suffices.
- Propagate with `?`. Don't `.unwrap()` outside tests/examples — use `.expect("reason")` at worst.
- **Ownership first**: prefer `&str` over `String` in function args, `&[T]` over `&Vec<T>`. Take ownership only when you need to store or mutate.
- Lifetimes: elide where possible. Name them (`'a`) only when the compiler asks.
- Traits are how you compose. Don't reach for OOP hierarchies — think capabilities.
- Async: pick an ecosystem early (`tokio` for most things, `async-std` if you must).
- Clippy lints are usually right. Address them, don't `#[allow(...)]` them without a comment.
