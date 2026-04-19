---
name: typescript
description: TypeScript idioms and type-system best practices
triggers: typescript, ts, type, interface, generic, enum, zod, tsconfig
---

# TypeScript

## Config

- `strict: true`. Always. Non-negotiable.
- `noUncheckedIndexedAccess: true` to catch off-by-one bugs.
- `moduleResolution: "bundler"` for Vite/Next; `"nodenext"` for Node libs.

## Types vs interfaces

- **type** for unions, intersections, tuples, mapped/conditional types, and object shapes that won't be extended.
- **interface** for object shapes that library users might extend (declaration merging).
- Consistency > correctness here — pick one style per codebase.

## Avoid

- `any` — use `unknown` and narrow with a type guard.
- Non-null assertion `!` — catches future refactors off guard. Prefer an explicit check or optional chaining.
- `as` casts without a runtime check. If you're reaching for `as`, you're lying to the compiler.
- Enums — use union-of-string-literals instead: `type Status = "idle" | "loading" | "success" | "error"`.

## Patterns

```ts
// discriminated unions
type Result<T> =
  | { ok: true; value: T }
  | { ok: false; error: Error }

// satisfies for type-safe object literals
const routes = {
  home: "/",
  about: "/about",
} satisfies Record<string, `/${string}`>

// parse external input with zod, not type assertions
const userSchema = z.object({ id: z.string(), name: z.string() })
type User = z.infer<typeof userSchema>
```

## Utility types worth knowing

`Partial<T>`, `Required<T>`, `Readonly<T>`, `Pick<T, K>`, `Omit<T, K>`, `Record<K, V>`, `Awaited<T>`, `ReturnType<T>`, `Parameters<T>`, `NonNullable<T>`.
