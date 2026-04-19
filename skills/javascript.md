---
name: javascript
description: JavaScript / TypeScript / Node conventions
triggers: javascript, js, ts, typescript, node, npm, yarn, pnpm, react, vite, next
---

# JavaScript / TypeScript

- Prefer `const` over `let`; never `var`.
- TypeScript: `strict: true`. Avoid `any` — use `unknown` + narrowing.
- Use async/await, not raw `.then()` chains.
- ESM (`import/export`) is default for new code. CommonJS only if the project requires it.
- Run `npm test` / `pnpm test` after changes that touch covered code.
- Lint: respect the project's `.eslintrc` / `biome.json`. Don't disable rules without justification.
- React: functional components + hooks. Keep components pure; side effects go in `useEffect`.
- Package.json: don't blindly bump versions — semver + peer deps matter.
