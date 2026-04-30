## Description

Build the two form pages for registering a new tag and a new anchor under `/accounts/:accountId/{tags,anchors}/new`. **Forms are native `<form>` elements** (no shadcn `Form`, no react-hook-form, no zod).

**Size:** S
**Files:**
- `frontend/src/pages/NewTag.tsx` (rewrite from stub set in task .2)
- `frontend/src/pages/NewAnchor.tsx` (rewrite from stub set in task .2)

## Approach

Both pages read `accountId` via `useParams<{accountId: string}>()`. The cancel button uses that param to route back to the correct portal: `/accounts/${accountId}/portal`.

- **NewTag:** shadcn `Card` with native `<form onSubmit={(e) => e.preventDefault()}>`:
  - shadcn `Input` for `label` (required)
  - shadcn `Input` for `hardware_id` (optional, marked "(optional)")
  - shadcn `Button` "Create tag" of `type="submit"` (no handler)
  - Cancel as `<Button asChild variant="ghost"><Link to={`/accounts/${accountId}/portal`}>Cancel</Link></Button>` — `asChild` produces a single `<a>` styled as a ghost button (correct DOM, no nested interactive elements).
- **NewAnchor:** same pattern:
  - shadcn `Input` for `label` (required)
  - shadcn `RadioGroup` for visibility (public/private). Default selection: public.
  - shadcn `Button` "Create anchor" of `type="submit"` (no handler)
  - Cancel as `<Button asChild variant="ghost"><Link to={...}>Cancel</Link></Button>` → portal

The shadcn `radio-group` component is added in task .1 — it does not require react-hook-form (it's a thin wrapper over Radix `RadioGroup`).

Both pages: layout is centered, single column, `max-w-md`. Page heading at the top ("Register a new tag" / "Register a new anchor").

## Investigation targets

**Required:**
- `frontend/src/components/ui/{card,input,label,button,radio-group}.tsx` — shadcn primitives
- `backend/devices/models.py` — Tag and Anchor field shapes
- `backend/api/devices.py` — request body shapes (for field naming only, not for actual fetches)
- https://reactrouter.com/6.30.1/hooks/use-params — `useParams` for accountId derivation
- https://ui.shadcn.com/docs/components/button#as-child — `asChild` prop documentation

**Optional:**
- https://ui.shadcn.com/docs/components/radio-group — RadioGroup usage

## Design context

- Page heading: `text-2xl font-semibold mb-6`.
- Optional field hint: `(optional)` suffix on label, `text-muted-foreground` color.
- Submit button: full-width within the Card (`w-full`).
- Cancel button: `<Button asChild variant="ghost">` wrapping a `<Link>` (single `<a>` in DOM).

## Acceptance

- [ ] NewTag at `/accounts/acc-1/tags/new` renders with `label` (required) and `hardware_id` (optional) inputs
- [ ] NewAnchor at `/accounts/acc-1/anchors/new` renders with `label` input and visibility radio (public/private)
- [ ] Both pages have Submit + Cancel buttons
- [ ] Cancel button uses `<Button asChild>` wrapping `<Link>` (single `<a>` element, not nested interactives) and navigates to `/accounts/${accountId}/portal`
- [ ] Cancel preserves the URL's accountId (verify with a non-`acc-1` value in the URL)
- [ ] Submit button is `type="submit"` with no-op handler
- [ ] Both pages render under the app-variant Layout
- [ ] Forms use shadcn `Input`, `Label`, `RadioGroup` (no shadcn `Form`)
- [ ] `npm run build` and `tsc --noEmit` clean

## Done summary
Rewrote NewTag.tsx and NewAnchor.tsx from stubs into shadcn Card-wrapped native <form> pages: required `label`, optional `hardware_id` (NewTag) / public-default visibility RadioGroup (NewAnchor), submit buttons, and `<Button asChild variant="ghost"><Link>` cancel buttons that route back to `/accounts/${accountId}/portal` using `useParams()` so the URL's accountId is preserved. `tsc --noEmit` and `vite build` both clean; codex impl-review verdict was SHIP.
## Evidence
- Commits: 6128f1db4c142239efaaae39489ef2f5bddf1283
- Tests: docker run --rm -v $PWD:/app -w /app node:20-alpine sh -c 'node node_modules/typescript/bin/tsc --noEmit', docker run --rm -v $PWD:/app -w /app node:20-alpine sh -c 'node node_modules/typescript/bin/tsc -b && node node_modules/vite/bin/vite.js build'
- PRs: