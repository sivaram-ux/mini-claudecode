---
name: nextjs
description: Next.js App Router patterns
triggers: next, nextjs, app router, server component, client component, route handler, metadata, layout
---

# Next.js (App Router)

## Server vs client

- **Default to server components.** Add `"use client"` only when you need: `useState`, `useEffect`, browser APIs, event handlers, or 3rd-party client libs.
- Data fetching happens in server components with plain `async` + `fetch`. No SWR/React Query needed on the server.
- Pass data from server components into client components as props — not through context.

## File conventions

```
app/
  layout.tsx          root layout (shared shell, fonts, metadata defaults)
  page.tsx            home page
  loading.tsx         Suspense fallback for this segment
  error.tsx           error boundary (must be a client component)
  not-found.tsx       404 handler
  (group)/            route group, not in URL
  [param]/            dynamic segment
  api/route.ts        route handler (GET/POST/...)
```

## Metadata & SEO

- Export `metadata` from every route for title/description/OG tags.
- `generateMetadata` for dynamic titles. Never set `<title>` in JSX.
- `viewport`, `themeColor`, `icons` — export from root layout.

## Styling

- Tailwind via `globals.css` imported in root layout.
- Fonts via `next/font/google` — `Inter` or `Geist`. Set a CSS variable and apply on `<body>`.

## Images

- Always use `next/image`. Specify `width` + `height` (or `fill` with a sized parent).
- External images need `remotePatterns` in `next.config.js`.

## Forms & actions

- Prefer **server actions** (`"use server"` functions invoked from forms). No REST boilerplate for mutations.
- Validate input with zod inside the action.
- Use `revalidatePath` / `revalidateTag` after a mutation.

## Route handlers

- `app/api/foo/route.ts` exports `GET`, `POST`, etc. — must return `Response` / `NextResponse`.
- Set `export const runtime = "edge"` when you want edge; default is node.

## Don'ts

- Don't put `"use client"` on the root layout. It poisons the whole app.
- Don't import server-only modules (fs, db clients) into client components.
- Don't `useEffect(() => fetch(...))` in a client component for data you can fetch server-side.
