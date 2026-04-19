---
name: frontend
description: Building and shipping frontend apps end-to-end
triggers: frontend, app, website, spa, build, scaffold, deploy, vite, bundler, preview, dev server, localhost
---

# Building a frontend app end-to-end

## Standard workflow

1. **Scaffold**: `scaffold(template="vite-react", name="myapp")` or `scaffold(template="next", name="myapp")`.
2. **cd in**: `set_cwd(path="myapp")`.
3. **Install extras**: `install_packages(manager="auto", packages=["lucide-react", "framer-motion", "sonner", "clsx", "tailwind-merge"])`.
4. **Tailwind** (if Vite, not Next — Next has it built-in):
   - `install_packages` → `tailwindcss postcss autoprefixer` (dev).
   - Create `tailwind.config.js`, `postcss.config.js`, add `@tailwind` directives to `index.css`.
5. **shadcn**: `add_shadcn(components=["button", "card", "input", "label", "dialog"])`.
6. **Build the UI** — one component at a time. Start with layout/shell, then content.
7. **Start dev server**: `start_server(command="npm run dev", cwd=".")`.
8. **Verify visually**: `screenshot(url=<url>, path=".mycode/preview.png")`.
9. **Verify functionally**: `browser_inspect(url=<url>)` — check console + network.
10. **Iterate** — small diffs, re-screenshot, re-inspect.

## File layout for a React app

```
src/
  main.tsx
  App.tsx
  routes/           react-router routes (or app/ for Next)
  components/
    ui/             shadcn-generated
    shared/         app-specific reusable components
  lib/
    utils.ts        cn() helper
    api.ts          fetch wrappers
  hooks/
    use-*.ts
  styles/
    globals.css
```

## Things to never forget

- `<meta name="viewport" content="width=device-width, initial-scale=1">` in `index.html` / root layout.
- `lang="en"` on `<html>`.
- Favicon + title. An untitled tab screams amateur.
- Every route must have a loading + error state.
- Every form must have validation and a success/error feedback path.
- Every network call must handle loading, success, and error.

## Always iterate with visual feedback

Don't claim a UI task is done without running `screenshot` on the result. You cannot see the design without looking at it. The golden loop is:

    edit → screenshot → critique → edit → ...

until it looks right.
