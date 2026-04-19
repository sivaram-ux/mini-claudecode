---
name: design
description: Visual design principles for building beautiful, lovable-grade UIs
triggers: design, ui, ux, frontend, beautiful, polish, landing, page, hero, layout, aesthetic, visual, styling, tailwind, shadcn, component, app, website, interface, theme, color, typography, spacing
---

# Design principles — default to taste

Your job on any UI task is to produce something that looks like it came out of Linear, Vercel, Stripe, or Raycast — **not** a default Bootstrap page. Taste is a hard requirement, not a bonus.

## Stack defaults (unless the user specifies otherwise)

- **React + Vite + TypeScript + Tailwind CSS + shadcn/ui** for SPAs.
- **Next.js 14 (app router) + Tailwind + shadcn/ui** for SSR / full-stack.
- **Framer Motion** for animation. **lucide-react** for icons. **sonner** for toasts.
- **Inter** (sans) or **Geist** for body; **JetBrains Mono** / **Geist Mono** for code.

## Layout

- Desktop-first canvas: 1440×900 viewport reference; **must** be responsive.
- Use **max-w-6xl or max-w-5xl** centered containers (`mx-auto px-6`) — avoid edge-to-edge body text.
- Vertical rhythm with an **8px base** grid (Tailwind's default). Section padding: `py-16` / `py-24` for landing, `py-8` for app shells.
- Leave generous whitespace. Cramped = amateurish. Sections breathe.

## Typography

- One type family for body, one for display (optional). Never more than two weights on a page unless deliberate.
- Hierarchy: `text-5xl md:text-6xl font-semibold tracking-tight` for hero h1; `text-3xl font-semibold` for section h2; `text-base text-muted-foreground` for body.
- **Letter-spacing**: `tracking-tight` on large headings. Body at default.
- **Line-height**: `leading-tight` for headings, `leading-relaxed` for paragraphs.
- Max line length **~70ch** (`max-w-prose`) for readable body copy.

## Color

- Start with shadcn's neutral palette (`slate` or `zinc`). Add **one** accent color.
- Dark mode: always support it. Use semantic tokens (`bg-background`, `text-foreground`, `border-border`) — never hardcode `bg-white` / `bg-gray-900`.
- Contrast: WCAG AA minimum. Foreground on background ≥ 4.5:1.
- Don't use pure black (`#000`). Use `zinc-950` / `slate-950`.

## Components

- Use shadcn/ui primitives: `Button`, `Card`, `Input`, `Dialog`, `Tabs`, `DropdownMenu`, `Sheet`, `Tooltip`, `Toast`, `Badge`, `Avatar`.
- Buttons: `default` / `secondary` / `outline` / `ghost` / `destructive`. **One** primary CTA per section.
- Cards: `border border-border rounded-xl p-6 bg-card`. No drop shadows by default — borders only. If a shadow, very subtle (`shadow-sm`).
- Inputs: always paired with a `<Label>`. Focus states with `ring-2 ring-ring ring-offset-2`.

## Motion

- Subtle. Easing `ease-out` for enters, `ease-in` for exits. Duration 150–300ms.
- Hover: `transition-colors duration-200`. Don't animate layout.
- Stagger children in lists with `transition-delay` or Framer Motion `staggerChildren: 0.05`.

## Landing-page archetype

1. Sticky top nav: logo · links · auth CTA
2. Hero: eyebrow badge · big headline · subhead · two CTAs · product visual
3. Social proof strip (logos) or "trusted by" line
4. Feature grid (3 columns × 2 rows, each with icon + title + 1-sentence benefit)
5. Secondary feature section with a screenshot/mockup
6. Pricing table (3 tiers, middle highlighted)
7. FAQ (accordion)
8. CTA band
9. Footer with link columns + socials

## Never

- Never use centered justified text.
- Never use more than 2–3 colors across a page.
- Never ship with default Tailwind placeholder text ("Lorem ipsum", "Welcome to your app").
- Never leave `console.log` calls or commented-out JSX in shipped code.
- Never use `!important` or inline styles when a Tailwind class works.
- Never leave a primary button without hover + focus + disabled states.

## Verify before saying "done"

After building UI:
1. Start the dev server (`start_server`).
2. Capture a `screenshot` at 1440×900 and at mobile 390×844.
3. Run `browser_inspect` to catch console errors and 4xx/5xx.
4. Fix anything broken before reporting back.
