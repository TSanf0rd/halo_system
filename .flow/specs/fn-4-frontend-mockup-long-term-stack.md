# Frontend mockup — long-term stack

## Problem

The frontend at `frontend/` is a fresh React 18 + Vite 5 + TypeScript scaffold (from PR #21) with seven 1-line page stubs, zero styling, zero components, and no data layer. We need a **visual mockup** of the primary user-facing routes that:
1. Establishes the long-term stack so we don't throw away the scaffolding when real interactivity lands.
2. Gives stakeholders a concrete picture of every page in the app.

The mockup is intentionally **visual-only** — no real interactivity, no auth gating, no backend integration. Forms render but don't submit; lists are populated from static fixtures.

## Quick commands

```bash
cd frontend
npm install                       # picks up Tailwind + shadcn deps after Task 1 lands
npm run dev                       # serves :5173
npm run build                     # production build, must succeed
npm run test:e2e                  # Playwright smoke specs
docker compose up --build         # container path
```

## Key Decisions

### Routes (7 total)
| Route | Page |
|---|---|
| `/` | Home — HALO explainer with hero + brief description + Login/Register CTAs |
| `/login` | Login form |
| `/register` | Register form (account signup, mirrors backend Account model) |
| `/accounts/:accountId/portal` | Client Portal — lists of tags + anchors for the account |
| `/accounts/:accountId/settings` | Settings — edit Account fields |
| `/accounts/:accountId/tags/new` | Register a tag form |
| `/accounts/:accountId/anchors/new` | Register an anchor form |

`:accountId` is a route param (not a hardcoded value). For the mockup, three IDs have defined meaning:
- **`acc-1`** — primary populated fixture (3–5 tags, 3–5 anchors, full Account record).
- **`acc-empty`** — same Account record shape but **empty `tags` and `anchors` arrays**, used to demonstrate and test the empty state without source edits.
- **Any other ID** — must resolve to a safe empty-fixture shape (same shape as `acc-empty`). Never throw on unknown IDs; this preserves the navigation robustness required by the navbar (which derives `accountId` from `useParams()` and may receive arbitrary values).

### Stack
- **Tailwind v4** (`tailwindcss`, `@tailwindcss/vite` plugin)
- **shadcn/ui components** copied via `npx shadcn@latest add` into `frontend/src/components/ui/`
- **React Router v6** for routing (already in place)
- **No** MSW, **no** openapi-typescript, **no** AuthProvider — deferred to follow-up epic
- **No shadcn `form` component** — pulls in `react-hook-form`, which is out of scope. Pages use native `<form>` + shadcn Input/Label/Button/Card.

### Visual style
- Clean & minimal: white/light, neutral grays, one accent color (default to shadcn neutral)
- Desktop-first; responsive to mobile via Tailwind defaults
- **No dark mode**

### Account model fields
`email`, `patient_name`, `patient_age`, `patient_diagnosis_stage`, `patient_notes`, `caretaker_name?`, `caretaker_email?` (mirrors `backend/accounts/models.py`).

### Form field sets
- **Login:** email + password
- **Register:** Account fields + password
- **Settings:** Account fields, pre-filled, no password
- **New Tag:** `label` + optional `hardware_id`
- **New Anchor:** `label` + visibility radio (public/private)

### Navbar — two visual states
- **Marketing nav** (on `/`, `/login`, `/register`): HALO logo + "Login" + "Register"
- **App nav** (on `/accounts/*`): HALO logo + "Portal" + "Settings" + fake "Logout" → `/`. App-nav links derive `accountId` from `useParams()` so navigation preserves the current account.

No real auth gating; variant is purely a function of the URL.

### Mock data
Single fixture module `frontend/src/mocks/data.ts` exporting `getMockData(accountId)` returning `{ account, tags, anchors }`. Behavior keyed by accountId per the route table above (`acc-1` populated, `acc-empty` and unknown IDs return safe empty shape).

### Linking buttons to routes
When a button is also a link (e.g., the "Add tag" button on Portal, the "Cancel" button on form pages), use shadcn's `asChild` prop: `<Button asChild><Link to={...}>Label</Link></Button>`. This produces a single `<a>` styled as a button (correct accessibility and HTML — not a `<button>` wrapping `<a>`).

### Testing
Existing Playwright specs continue to pass. New smoke spec per route asserts page renders and key elements visible. No interaction tests.

### Docker
`frontend/Dockerfile` and `frontend/docker-compose.yml` need **no edits**. New deps picked up by existing `npm install` step. Contributors must `docker compose up --build` after deps land.

## Edge Cases

- Empty portal: `acc-empty` fixture (or unknown accountId) → empty-state CTA linking to the appropriate `/new` form
- Stub logout: navigates to `/`; no auth state to clear
- 404 catch-all in `App.tsx` shows "Page not found"
- Mobile narrow viewport: layout reflows; tables may scroll horizontally (acceptable per desktop-first)
- shadcn upgrades: source-owned components require manual diffs, not `npm update`
- Unknown accountId in URL: never throw; render the safe empty fixture (same path as `acc-empty`)

## Open Questions (deferrable defaults)

1. Accent color / brand mark — default to shadcn neutral
2. Logo treatment — text "HALO" vs SVG; default to text
3. Dummy data approach — hand-written vs faker; default to hand-written
4. `frontend/temp.txt` cleanup — defaulting to leave (prior teammate request)
5. ARCHITECTURE.md / `frontend/SPEC.md` updates — out of scope here

## Out of Scope (explicit)

- Real interactivity, real auth, MSW, openapi-typescript, dark mode, animations, i18n, form validation libraries (zod/RHF), toast system
- Issue #22 (read-only admin board rebuild) — separate epic
- ARCHITECTURE.md / SPEC.md updates — separate epic
- shadcn `form` component (pulls in RHF) and `dialog` component (uses zod patterns)

## Early proof point

Task `fn-4-frontend-mockup-long-term-stack.1` proves the stack integrates: Tailwind v4 + `@tailwindcss/vite` + `npx shadcn@latest init` + `tsc --noEmit` strict + `vite build` + `docker compose up --build` all working together. If it fails, reconsider stack choice (drop shadcn, fall back to plain Tailwind; or switch to Mantine) before continuing.

## Requirement coverage

| Req | Description | Task(s) |
|-----|-------------|---------|
| R1  | All seven routes render without errors in `npm run dev` | .2 (routes), .3 (marketing pages), .4 (portal+settings), .5 (new tag/anchor) |
| R2  | `docker compose up --build` from `frontend/` serves the mockup on `:5173` | .1 (verifies in acceptance), .6 |
| R3  | `npm run build` succeeds with strict TS | .1 (initial), .2/.3/.4/.5 (must not regress) |
| R4  | Playwright smoke specs pass for every route | .2 (updates portal.spec), .3 (updates homepage.spec + auth.spec for new copy and required/optional Register contract), .6 (adds new specs) |
| R5  | Visual style is consistent (shared layout, shadcn typography/spacing) | .1, .2 |
| R6  | Navbar shows marketing variant on `/`/`/login`/`/register`, app variant on `/accounts/*`; app nav preserves accountId | .2 |
| R7  | Mockup looks intentional, not browser-default styling | .1 (theme), .2 (layout), .3/.4/.5 (page polish) |
| R8  | Forms render with appropriate inputs and a submit button (no handlers) | .3 (login/register), .4 (settings), .5 (new tag/anchor) |
| R9  | Portal lists render fixture rows + empty-state UI (testable at `/accounts/acc-empty/portal`) | .4 |
| R10 | No backend regressions (frontend-only) | enforced by every task's file scope |

## Acceptance

- [ ] All seven routes render without errors in `npm run dev`
- [ ] `docker compose up --build` from `frontend/` serves the mockup on `:5173`
- [ ] `npm run build` succeeds (strict TS, vite produces `dist/`)
- [ ] Playwright smoke tests pass for every route, including empty-portal at `/accounts/acc-empty/portal`
- [ ] Visual style consistent across pages
- [ ] Navbar variants correct per route group; app-nav preserves accountId via `useParams()`
- [ ] Forms render with inputs + submit (no handlers); no shadcn `Form`
- [ ] Portal lists render with fixture rows for `acc-1`; empty-state UI renders for `acc-empty` and unknown IDs
- [ ] No `backend/` files modified
