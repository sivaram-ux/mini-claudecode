---
name: react
description: Idiomatic React — hooks, composition, data flow
triggers: react, jsx, tsx, hook, hooks, component, state, useeffect, usestate, context, props
---

# React

## Defaults

- Functional components only. Class components are legacy.
- TypeScript. Props typed; don't spread `any`.
- One component per file. Filename matches component (`Button.tsx`).
- Co-locate the component with its styles, tests, and trivial subcomponents.

## State & data

- **useState** for local state. **useReducer** once branches get > 3 cases.
- **Zustand** or **Jotai** for cross-tree state — not Context + reducer gymnastics.
- **TanStack Query** for server state. Never useEffect-then-fetch.
- Derived values go in render, not useState. If you find yourself `setX` inside useEffect from another state, it's derived — compute it directly.

## Effects

- Effects are for *synchronizing with external systems* (DOM, network, subscriptions). Not for reacting to user actions — use event handlers.
- Always include a cleanup when subscribing.
- Every dependency the effect reads must be in the deps array. If the linter complains, fix the code, don't silence the rule.

## Composition

- Prefer **children as function** or render-prop patterns for flexibility.
- Extract a custom hook (`useXxx`) when logic is reused OR when a component's body exceeds ~30 lines of hooks.
- Avoid prop-drilling past 2 levels — lift state or use a store.

## Performance

- Don't premature-optimize. Measure first (React DevTools Profiler).
- `useMemo` / `useCallback` only when profiling shows the cost of re-renders.
- `React.memo` for list items of non-trivial components.
- Keys on lists must be **stable and unique** — never array index for sortable/filterable lists.

## Forms

- Controlled inputs with `useState` for small forms.
- **react-hook-form + zod** for real forms. Never write your own validator.
- Always associate `<Label htmlFor={id}>` with inputs.

## Accessibility

- Every interactive element is a real `<button>` or `<a>`. No clickable divs.
- Focus rings are never hidden without a replacement.
- `aria-label` on icon-only buttons.
- Modal/Dialog: trap focus, ESC closes, return focus on close — use shadcn `<Dialog>` which does this for you.
