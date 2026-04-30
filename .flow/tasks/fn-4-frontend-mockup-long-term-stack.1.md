## Description

Install and configure Tailwind v4 + shadcn/ui in `frontend/` so subsequent tasks can use shadcn components and Tailwind utilities. This is the early proof point for the stack — if it doesn't integrate cleanly, reconsider the pick before building pages.

**Size:** M
**Files:**
- `frontend/package.json` (new deps)
- `frontend/package-lock.json` (regenerated)
- `frontend/vite.config.ts` (add `@tailwindcss/vite` plugin + path alias)
- `frontend/tsconfig.json` (path alias `@/* → src/*`)
- `frontend/src/index.css` (new — `@import "tailwindcss"` + shadcn theme tokens)
- `frontend/src/main.tsx` (import `./index.css`)
- `frontend/src/lib/utils.ts` (new — `cn()` helper from shadcn init)
- `frontend/components.json` (new — shadcn config)
- `frontend/src/components/ui/{button,input,label,card,table,radio-group}.tsx` (new — added via `npx shadcn@latest add`)

## Approach

1. `npm install -D tailwindcss @tailwindcss/vite`
2. Add `tailwindcss()` plugin to `vite.config.ts` plugins array. Add `resolve.alias` for `@` → `./src`.
3. Add `paths` to `tsconfig.json` for `@/*` → `["./src/*"]`.
4. Create `src/index.css` with `@import "tailwindcss";` and import it from `src/main.tsx`.
5. `npx shadcn@latest init` — accept defaults: New York style, neutral base color, CSS variables yes, RSC no.
6. `npx shadcn@latest add button input label card table radio-group` — these are the components every other task in this epic needs. **Do NOT add `form`** — the shadcn `Form` component pulls in `react-hook-form`, which the epic explicitly excludes (form validation libraries are out of scope). Pages will use native `<form>` with `Input`/`Label`/`Card`/`Button`.
7. Smoke-check: render a `<Button>Test</Button>` somewhere temporarily → `npm run dev` shows it styled → revert the temp render.
8. **Verify Docker build:** run `docker compose up --build` from `frontend/` and confirm the dev server starts on `:5173` with Tailwind classes applying. The `frontend/Dockerfile`'s `npm install` step should pick up the new deps without Dockerfile edits — this verifies that assumption.

## Investigation targets

**Required:**
- `frontend/vite.config.ts` — current Vite config to extend
- `frontend/tsconfig.json` — strict TS settings to preserve
- `frontend/src/main.tsx` — entry point
- `frontend/Dockerfile` — confirms `npm install` will pick up new deps without Dockerfile edits
- https://ui.shadcn.com/docs/installation/vite — official Vite + Tailwind v4 setup guide
- https://tailwindcss.com/docs/installation/using-vite — Tailwind v4 Vite plugin

## Design context

The shadcn `init` command writes `src/index.css` with HSL-token theme variables (--background, --foreground, --primary, etc.). Default neutral theme is fine for the clean & minimal style — no custom tokens needed in this task. Keep the `cn()` helper at `src/lib/utils.ts` since shadcn components import from there.

## Key context

- Tailwind v4 is **CSS-first** — no `tailwind.config.js` needed by default. Theme extensions go via `@theme` directive in CSS, not JS config.
- shadcn v3+ supports Tailwind v4. Use the **Vite + Tailwind v4** doc page, not legacy v3 instructions.
- `tsconfig.json` already has `noUnusedLocals: true` — any temp `<Button>` smoke render must be removed before commit or the build will fail.
- **Excluded shadcn components:** `form`, `dialog` (uses RHF and zod under the hood respectively for the canonical patterns). Build forms with native `<form>` + Input/Label/Button; if a modal is ever needed, use `Card` + conditional render.

## Acceptance

- [ ] `npm run dev` starts on :5173 with a Tailwind utility class (e.g., `bg-blue-500`) actually applying styles
- [ ] `npm run build` succeeds and produces `dist/`
- [ ] `npx tsc --noEmit` passes (strict mode)
- [ ] `docker compose up --build` from `frontend/` boots the dev container with Tailwind classes applying (verifies no Dockerfile edits needed)
- [ ] `frontend/components.json`, `frontend/src/lib/utils.ts`, `frontend/src/index.css`, and `frontend/src/components/ui/{button,input,label,card,table,radio-group}.tsx` all exist
- [ ] No regressions to existing Playwright smoke specs

## Done summary
Scaffolded Tailwind v4 + shadcn/ui (New York, neutral) in `frontend/`: `@tailwindcss/vite` plugin wired in `vite.config.ts`, `@/*` path alias in `tsconfig.json`, `cn()` helper at `src/lib/utils.ts`, theme tokens in `src/index.css`, and source-owned `button/input/label/card/table/radio-group` components — no shadcn `form`/`dialog` per epic exclusions. Verified `tsc --noEmit`, `vite build`, dev server (Tailwind utilities apply), and `docker compose up --build` all green; codex review SHIP after fixing runtime `shadcn` dep, wrong style preset, and a button hover selector that targeted descendant anchors instead of the root.
## Evidence
- Commits: 9113c24c1873127cfd4ebe5eb86c5cc20f3c7d95, d35ee333fce4abe36e705b9b8d8c1283717e46d9
- Tests: docker run --rm -v $(pwd):/app -w /app node:20-alpine npx tsc --noEmit (clean), docker run --rm -v $(pwd):/app -w /app node:20-alpine npm run build (vite produced dist/, 14.67 kB css, 165 kB js), docker run --rm -d -p 5173:5173 -v $(pwd):/app -w /app node:20-alpine npm run dev -- --host (HTTP 200 + Tailwind v4 scan emitted bg-blue-500 and hover:bg-primary/90), docker compose up --build (frontend-frontend-1 booted; HTTP 200 on :5173 with Tailwind CSS served), playwright specs unchanged (no regressions in spec source; existing Alpine Dockerfile cannot run chromium binary, pre-existing infrastructure constraint)
- PRs: