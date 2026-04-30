## Description

Create the Client Portal (lists tags + anchors) and Settings (edit Account) pages, both under `/accounts/:accountId/*`. Add the shared mock fixture module that both pages read from. **Provide a routeable empty-state path** (`accountId === 'acc-empty'`) so the empty state is reachable in tests without source edits. **Unknown accountIds must resolve to the safe empty fixture** — never throw — so navbar links derived from arbitrary `useParams()` values stay robust.

**Size:** M
**Files:**
- `frontend/src/mocks/data.ts` (new — fixture exports keyed by accountId)
- `frontend/src/pages/ClientPortal.tsx` (rewrite — render two tables)
- `frontend/src/pages/Settings.tsx` (rewrite from stub set in task .2 — pre-filled native form)

## Approach

- **`mocks/data.ts`** exports a function `getMockData(accountId: string)` returning `{ account, tags, anchors }`:
  - For `acc-1`: 3–5 hand-written tags + 3–5 hand-written anchors + a populated Account (all backend fields). Tag fields: `id`, `label`, `hardware_id`, `created_at`. Anchor fields: `id`, `label`, `visibility: 'public'|'private'`, `owner_account_id`.
  - For `acc-empty`: a populated Account but **empty `tags` and `anchors` arrays**. Used to demonstrate the empty state.
  - **For any other accountId: return the same safe empty shape as `acc-empty`** (a synthesized empty Account record with placeholder values, plus empty tags/anchors). **Never throw.** This mandate is what allows the navbar's `useParams()`-derived links to be robust against arbitrary IDs.
- **Portal:** read `accountId` via `useParams()`, call `getMockData(accountId)`. Two shadcn `Table`s — tags + anchors. Columns:
  - Tags: `label`, `hardware_id`, `created_at` (formatted as locale date).
  - Anchors: `label`, `visibility`, `owner` (show "you" if `owner_account_id` matches `accountId`, else "—").
  Above each table: section heading + an "Add tag" / "Add anchor" link rendered as `<Button asChild variant="outline"><Link to={...}>Add tag</Link></Button>` (the `asChild` prop makes shadcn render the child element with button styling — produces a single `<a>`, not a `<button>` wrapping `<a>`). Links: `/accounts/${accountId}/tags/new` and `/accounts/${accountId}/anchors/new`.
  Empty state: when the array is empty, show a centered `Card` with "No tags yet" + an "Add your first tag" CTA, also using `<Button asChild>` with a `<Link>`. The `acc-empty` fixture makes this directly testable at `/accounts/acc-empty/portal`.
- **Settings:** read `accountId` via `useParams()`, call `getMockData(accountId)`. Render a native `<form onSubmit={(e) => e.preventDefault()}>` with all Account fields, `defaultValue` from the fixture's account. Submit `Button type="submit"` "Save changes" (no handler). Field types:
  - `email`, `patient_name`, `patient_diagnosis_stage`, `caretaker_name`, `caretaker_email` → shadcn `Input` (text/email).
  - `patient_age` → shadcn `Input` with `type="number"`.
  - **`patient_notes` → styled `<textarea>`** (Tailwind classes matching shadcn Input look — same border, padding, focus ring). This mirrors task .3's Register page treatment so multi-line content renders consistently across both forms.
  Single column, `max-w-2xl`. Use shadcn `Label` above each input.

## Investigation targets

**Required:**
- `frontend/src/components/ui/{table,card,input,label,button}.tsx` — shadcn primitives
- `backend/accounts/models.py` — Account fields
- `backend/devices/models.py` — Tag and Anchor field shapes (for fixture authenticity)
- https://ui.shadcn.com/docs/components/button#as-child — `asChild` prop documentation

**Optional:**
- `frontend/static/js/columns.js` (in git history at commit `38f3331`) — reference for which columns the deleted admin board showed

## Design context

- Tables: shadcn `Table` defaults (zebra striping, padded rows).
- Fixture data should be plausible: tag labels like "Bedroom Tag", "Front Door Tag"; anchor labels like "Living Room Anchor", "Garage Anchor"; visibility mix.
- Settings form layout: vertical, label above input, `space-y-4` between fields. Optional fields visually distinguished ("(optional)").
- Section heading typography: shadcn `h2` style or a plain `<h2 className="text-2xl font-semibold mb-4">`.
<!-- Updated by plan-sync: fn-4-frontend-mockup-long-term-stack.1 used shadcn New York Input classes (bg-transparent, py-1, shadow-sm, ring-1, no ring-offset-*) instead of the legacy bg-background/py-2/ring-2/ring-offset-* classes; mirrored that here. -->
- `<textarea>` Tailwind classes: `flex min-h-[80px] w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50` (mirrors the actual `frontend/src/components/ui/input.tsx` from task .1 — drop `h-9`, keep `min-h-[80px]`, omit the `file:*` classes that are input-only).

## Acceptance

- [ ] Portal at `/accounts/acc-1/portal` renders both tables populated with fixture data
- [ ] Portal at `/accounts/acc-empty/portal` renders empty-state UI for both tables (no source edits required)
- [ ] Portal at `/accounts/some-bogus-id/portal` renders the same empty state without throwing (verifies safe-fallback contract)
- [ ] "Add tag" and "Add anchor" buttons use `<Button asChild>` wrapping `<Link>` (single `<a>` in DOM, not nested interactives) and link to `/accounts/${accountId}/{tags,anchors}/new`
- [ ] Settings at `/accounts/acc-1/settings` pre-fills every field from the fixture's account
- [ ] Settings renders `patient_notes` as a `<textarea>` styled to match shadcn Input
- [ ] All other Account fields use shadcn `Input` with appropriate `type` (`email`, `number`, etc.)
- [ ] Submit button is `type="submit"` with no-op handler
- [ ] Forms use shadcn `Input`, `Label` (no shadcn `Form`)
- [ ] Both pages render under the app-variant Layout
- [ ] `npm run build` and `tsc --noEmit` clean

## Done summary
Rewrote ClientPortal and Settings to read from a new `frontend/src/mocks/data.ts` fixture (`getMockData(accountId)` — populated for `acc-1`, empty for `acc-empty`, safe-empty fallback for unknown ids so navbar `useParams()` links never throw). Portal renders Tags + Anchors as shadcn Tables with `Button asChild`/`Link` add-buttons and a Card empty-state CTA; Settings is a native form with shadcn Input/Label, `defaultValue` pre-fills from the fixture, and a `<textarea>` styled to match the shadcn New York Input per the plan-sync note. `tsc --noEmit` and `vite build` clean; codex review verdict: SHIP.
## Evidence
- Commits: be9addcccf246bdf947e646cb97d5e075a96d0e6
- Tests: docker run --rm -v frontend:/app -w /app node:20-alpine sh -c 'npm install && tsc --noEmit && vite build' (clean)
- PRs: