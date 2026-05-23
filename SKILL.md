---
name: shadcn-ui-docs
description: Bundled offline mirror of the **shadcn/ui documentation** (`ui.shadcn.com/llms.txt` index + per-page `.md` for every doc page — installation guides for Next.js/Vite/Remix/Astro/Laravel/Gatsby/React-Router/TanStack, all ~60 components, CLI / components.json / theming / dark mode / RTL / forms / monorepo / React 19 / Tailwind v4, registry & registry-item schemas, MCP server). Use whenever you need authoritative shadcn/ui details — component props/anatomy/install snippets, Tailwind v4 setup, CLI flags, `components.json` keys, registry schema fields, theming variables, MCP integration. Trigger on `shadcn`, `shadcn/ui`, `npx shadcn add`, `components.json`, `registry.json`, `registry-item.json`, Radix-based component names (Dialog/Sheet/Combobox/DataTable/Sidebar/Sonner/…), or "according to shadcn docs". Also Chinese — "shadcn 文档", "shadcn 组件", "shadcn 注册表".
---

# shadcn-ui-docs

This skill is an offline mirror of [ui.shadcn.com/docs](https://ui.shadcn.com/docs). Whenever a question hinges on shadcn/ui behavior — component anatomy, install commands, `components.json` keys, registry schema, theming tokens, framework-specific setup — **read `references/INDEX.md` first** and then the relevant `references/pages/<slug>.md` rather than guessing or web-searching. The mirror stays in sync via `scripts/crawl.py`.

## Layout

```
shadcn-ui-docs/
├── SKILL.md                  # this file
├── scripts/
│   ├── crawl.py              # fetch llms.txt index + each page's .md
│   └── update-docs.sh        # crawl + commit + push (one-shot updater)
└── references/
    ├── INDEX.md              # grouped, clickable table of contents
    ├── llms.txt              # verbatim upstream index
    └── pages/
        ├── _overview.md      # the leading shadcn/ui blurb
        ├── cli.md            # CLI reference
        ├── components-json.md
        ├── theming.md
        ├── installation-next.md
        ├── components-button.md
        ├── …                 # ~109 pages total
        └── schema-registry-item.md
```

## How to consume

1. Always start with `references/INDEX.md` — it groups every page by section
   (Overview / Installation / Components: Form & Input / Layout & Navigation /
   Overlays & Dialogs / Feedback & Status / Display & Media / Misc / Dark Mode /
   RTL / Forms / Advanced / MCP / Registry / Schemas).
2. Then open the matching `pages/<slug>.md`. Slugs are the URL path with the
   leading `docs/` stripped and `/` replaced by `-`, e.g.
   `docs/components/data-table` → `components-data-table.md`,
   `docs/installation/next` → `installation-next.md`.
3. Each page file begins with an HTML comment block carrying `title`, `section`,
   `source`, `raw` and `description` — useful when grepping.

Useful grep recipes:

```bash
# outline every page
grep -nE "^# " references/pages/*.md

# find every page that mentions a topic
grep -lin "Server Action" references/pages/*.md

# show the install snippet for a component
sed -n '/^## Installation/,/^## /p' references/pages/components-button.md
```

## Refreshing the mirror

```bash
scripts/update-docs.sh                  # crawl + show diff (no commit)
scripts/update-docs.sh --commit         # crawl + commit if anything changed
scripts/update-docs.sh --commit --push  # also push origin/main
```

Override the index URL with `INDEX_URL=...`; default is `https://ui.shadcn.com/llms.txt`. Run when shadcn ships a new component, a new framework installer, a registry schema change, or you see a stale answer in the file (the `_Last synced:_` line in `INDEX.md` tells you how old it is).

Implementation notes for the crawler:

- Each `- [Title](url): description` link in `llms.txt` whose URL is on `ui.shadcn.com` is fetched as `<url>.md`. shadcn's docs site serves the original markdown source (frontmatter + MDX-style components like `<CodeTabs>` / `<TabsList>`) when you append `.md`.
- JSON-schema entries (`/schema/registry.json`, `/schema/registry-item.json`) are saved verbatim — they are real JSON Schema, not markdown.
- Fetches run in a small thread pool (default 8 workers). 404s are listed in `INDEX.md` under a `## Failed` section instead of failing the run.

## Companion skills

- For **building a Next.js/Vite app on top of shadcn** end-to-end (file layout, Tailwind v4 wiring, AI-chat UI, testing) → **`frontend-build-2026`**.
- For high-design **frontend visuals & layouts** that happen to use shadcn primitives → **`frontend-design`**.
- For **OpenAI / Anthropic / Gemini API** specifics referenced from shadcn AI examples → **`openai-docs`**, **`anthropic-docs`**, **`gemini-docs`**.

## Licensing / attribution

Content under `references/` is © Vercel / shadcn / contributors, fetched from the public `ui.shadcn.com` docs site under their MIT license and redistributed for offline LLM-context use. Treat it as a cache, not original work. If shadcn changes terms or the URL moves, update `crawl.py` and re-fetch.
