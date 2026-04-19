---
name: tailwind
description: Tailwind CSS usage and conventions
triggers: tailwind, css, utility, class, classname, twmerge, cva, clsx
---

# Tailwind

## Core rules

- Utility-first. Extract a component only when the exact same class string repeats 3+ times.
- Order classes: layout → box → typography → color → state → responsive. Use the official Prettier plugin (`prettier-plugin-tailwindcss`) to auto-sort.
- Use `cn()` (from `clsx` + `tailwind-merge`) to merge conditional classes. Never string-concatenate class names.
- Responsive: mobile-first. `text-sm md:text-base lg:text-lg` — never `lg:text-base md:text-sm`.

## Design tokens

- Use **semantic tokens from shadcn**: `bg-background`, `text-foreground`, `bg-muted`, `text-muted-foreground`, `bg-primary`, `text-primary-foreground`, `border-border`, `ring-ring`.
- Never hardcode `bg-white`, `bg-gray-900`, `text-black` in components. Those break dark mode.

## Spacing

- Stick to the default scale (0, 0.5, 1, 2, 3, 4, 6, 8, 12, 16, 24). No arbitrary values unless matching a pixel-perfect design.
- Section padding: `py-16 md:py-24`. Card padding: `p-6`. Button padding: shadcn defaults.

## Common patterns

```tsx
// CTA button
<Button size="lg" className="gap-2">
  Get started <ArrowRight className="size-4" />
</Button>

// Card
<div className="rounded-xl border border-border bg-card p-6">
  <h3 className="text-lg font-semibold">Title</h3>
  <p className="mt-2 text-sm text-muted-foreground">Body</p>
</div>

// Section wrapper
<section className="mx-auto max-w-6xl px-6 py-24">...</section>

// Grid
<div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">...</div>
```

## Anti-patterns

- ❌ `style={{ color: "red" }}` when `text-red-500` exists.
- ❌ Long arbitrary values (`w-[387.5px]`) — round to the scale.
- ❌ `!important` (`!text-white`) — restructure the selector instead.
- ❌ Repeating the same 20-class string in 5 places — extract a component.
