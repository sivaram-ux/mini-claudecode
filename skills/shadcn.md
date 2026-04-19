---
name: shadcn
description: shadcn/ui component library usage
triggers: shadcn, radix, component, button, dialog, sheet, dropdown, popover, form, toast, card
---

# shadcn/ui

## Install into an existing project

```
npx shadcn@latest init -d     # accepts sensible defaults: Slate, CSS variables, src/
npx shadcn@latest add button card input label dialog dropdown-menu tabs
```

Use the `add_shadcn` tool — it handles init + adds in one step.

## Core components to reach for first

| Need | Component |
|---|---|
| CTA / action | `Button` (variants: default, secondary, outline, ghost, destructive, link) |
| Surface / container | `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` |
| Form field | `Input`, `Textarea`, `Label`, `Select`, `Checkbox`, `RadioGroup`, `Switch` |
| Overlay | `Dialog`, `Sheet`, `AlertDialog`, `Drawer` (mobile) |
| Menu | `DropdownMenu`, `ContextMenu`, `NavigationMenu` |
| Feedback | `Toast` (or use `sonner`), `Skeleton`, `Progress`, `Badge` |
| Tooltips | `Tooltip`, `HoverCard`, `Popover` |
| Navigation | `Tabs`, `Accordion`, `Breadcrumb`, `Pagination` |
| Data | `Table`, `Command` (⌘K palette) |

## Patterns

### Forms: always react-hook-form + zod

```tsx
const schema = z.object({ email: z.string().email() })
const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) })
```

Wrap in `<Form {...form}>` and use `FormField` / `FormItem` / `FormLabel` / `FormControl` / `FormMessage`.

### Command palette (⌘K)

Every app above toy-scale should have one. `Command` + `CommandDialog` + keyboard shortcut on `cmd+k` / `ctrl+k`.

### Toasts

Prefer **sonner** over the built-in toast (smoother). `npx shadcn@latest add sonner`, then `<Toaster />` in root layout; call `toast.success(...)` / `toast.error(...)`.

### Dark mode

Use **next-themes** with Next.js, or a small `ThemeProvider` with `data-theme` attribute for Vite. shadcn's CSS variables swap automatically.

## Don't

- Don't modify `components/ui/*` beyond tweaks — those are shadcn-owned.
- Don't rebuild a shadcn component by hand just because you want one tiny change — extend it.
- Don't skip the `cn(...)` wrapper on `className` — it breaks variant merging.
