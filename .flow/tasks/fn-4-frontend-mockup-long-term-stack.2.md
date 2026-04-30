## Description

Restructure routing in `App.tsx` to match the locked epic route table, build a shared `Layout` component with a dual-variant navbar (marketing vs app), and stub the new pages so all routes resolve. Delete the obsolete `Admin.tsx` and `TagManagement.tsx` (their routes are no longer in scope here; admin is tracked separately under issue #22). **Update `frontend/tests/portal.spec.ts`** as part of this task so the existing test suite stays green after this lands — the current spec hits `/client` and `/tags`, both of which are removed here.

**Size:** M
**Files:**
- `frontend/src/App.tsx` (rewrite — new route table)
- `frontend/src/components/Layout.tsx` (new — wraps `<Outlet/>` with navbar)
- `frontend/src/components/Navbar.tsx` (rewrite — dual variant via `useLocation`, app-nav links use `useParams()` to derive `accountId`)
- `frontend/src/pages/NotFound.tsx` (new — 404 catch-all)
- `frontend/src/pages/Settings.tsx` (new stub — reads `accountId` via `useParams()`)
- `frontend/src/pages/NewTag.tsx` (new stub — reads `accountId` via `useParams()`)
- `frontend/src/pages/NewAnchor.tsx` (new stub — reads `accountId` via `useParams()`)
- `frontend/tests/portal.spec.ts` (update — point at new portal URL, drop the `/tags` assertion)
- Delete `frontend/src/pages/Admin.tsx`
- Delete `frontend/src/pages/TagManagement.tsx`

## Approach

- Routes (in `App.tsx`):
  - `/` → `Home` (marketing nav)
  - `/login` → `Login` (marketing nav)
  - `/register` → `Register` (marketing nav)
  - `/accounts/:accountId/portal` → `ClientPortal` (app nav)
  - `/accounts/:accountId/settings` → `Settings` (app nav)
  - `/accounts/:accountId/tags/new` → `NewTag` (app nav)
  - `/accounts/:accountId/anchors/new` → `NewAnchor` (app nav)
  - `*` → `NotFound`
- Wrap all routes with a `<Layout>` element using React Router v6 nested-route pattern (`<Route element={<Layout/>}>` parent).
- `Layout` uses `<Outlet/>` for child rendering. Renders `<Navbar/>` above outlet.
- `Navbar` reads `useLocation().pathname`; if it matches `/accounts/`, render the app variant; else marketing variant.
- **App-nav links derive `accountId` from `useParams()`** so navigation preserves the current account in the URL. (Marketing nav has no params.)
- App-nav "Logout" link is a static `<Link to="/">` since logout intent is to leave the account context.
- Marketing nav: HALO text mark + "Login" + "Register" links.
- Stub pages (Settings, NewTag, NewAnchor) are minimal: `<h1>Settings</h1>` etc., **and call `useParams<{accountId: string}>()`** to confirm the param plumbing works (even if unused visually). Tasks .3–.5 fill content in.
- Update `frontend/tests/portal.spec.ts`: replace the two old tests with a single smoke test that navigates to `/accounts/acc-1/portal` and asserts a stub element (e.g., the page heading or the app navbar's "Portal" link). Task .6 will expand this to full assertions.

## Investigation targets

**Required:**
- `frontend/src/App.tsx` — current route shape to replace
- `frontend/src/components/Navbar.tsx` — current navbar to rewrite
- `frontend/tests/portal.spec.ts` — current spec to update so suite stays green
- https://reactrouter.com/6.30.1/start/tutorial#nested-routes — nested layout routes pattern
- https://reactrouter.com/6.30.1/hooks/use-location — `useLocation` for variant switching
- https://reactrouter.com/6.30.1/hooks/use-params — `useParams` for account-scoped links

**Optional:**
- `frontend/src/pages/Home.tsx` etc. — current stub pages (will keep, contents become Task .3's job)

## Design context

Layout should use shadcn typography defaults — no custom Tailwind beyond container max-width and padding. Navbar is a horizontal flex with the logo on the left and links on the right. Use shadcn's `Button` with `variant="link"` or `variant="ghost"` for navbar links.

## Acceptance

- [ ] All 7 routes plus 404 catch-all render their pages without errors
- [ ] Marketing nav renders on `/`, `/login`, `/register`
- [ ] App nav renders on every `/accounts/:accountId/*` route (test with `acc-1`)
- [ ] App nav's Portal/Settings links preserve the current `accountId` (verify with a `accountId` other than `acc-1` in the URL)
- [ ] App nav's Logout link navigates to `/`
- [ ] 404 page renders for unknown URLs
- [ ] `npm run build` succeeds, `tsc --noEmit` clean
- [ ] `frontend/src/pages/Admin.tsx` and `frontend/src/pages/TagManagement.tsx` no longer exist
- [ ] `npx playwright test` passes — the updated `portal.spec.ts` plus the unchanged `homepage.spec.ts` and `auth.spec.ts` all green

## Done summary
Restructured the frontend around the locked epic route table: rewrote App.tsx with seven account-scoped routes plus a 404 catch-all wrapped in a new shared Layout component, and rewrote Navbar with a dual-variant (marketing vs app) driven by useMatch('/accounts/:accountId/*') so app-nav links only render when the URL actually captures an accountId. Added stub Settings, NewTag, NewAnchor, and NotFound pages, deleted the obsolete Admin.tsx and TagManagement.tsx, and updated portal.spec.ts to hit the new /accounts/acc-1/portal URL with an app-navbar assertion — all four Playwright tests pass and tsc --noEmit + npm run build are clean.
## Evidence
- Commits: 7c5ec08, 22cbbd19f84e340d4c17997cc8d802a4b5636e90
- Tests: docker node:20-alpine: npx tsc --noEmit (clean), docker node:20-alpine: npm run build (vite build succeeded), docker mcr.microsoft.com/playwright:v1.59.1-jammy: npx playwright test (4 passed)
- PRs: