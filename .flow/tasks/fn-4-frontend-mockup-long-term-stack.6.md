## Description

Update existing Playwright specs for the new URL structure and add new specs for the routes introduced in this epic. All specs are smoke-only — assert page renders and key elements visible. No interaction tests.

Note: `frontend/tests/portal.spec.ts` was minimally updated in task .2 to keep the suite green after route changes. This task expands it to a full smoke spec and adds new specs for every other route, including the empty-portal state at `/accounts/acc-empty/portal`.

<!-- Updated by plan-sync: task .3 already shipped the homepage and auth spec updates (commits 704b8cb / f2aa31d). homepage.spec.ts asserts the hero `<h1>` plus the "Log in" / "Create account" CTA links; auth.spec.ts asserts `<h1>` headings ("Log in", "Create account"), every Register field label including the `(optional)` suffix on caretaker_*, and the `required` HTML attribute on email/password/patient_name/patient_age/patient_diagnosis_stage/patient_notes. Treat those two files as DONE — this task only needs to (a) verify they still pass and (b) add the new specs below. -->


**Size:** M
**Files:**
- `frontend/tests/homepage.spec.ts` (already updated in task .3 — verify only)
- `frontend/tests/auth.spec.ts` (already updated in task .3 — verify only)
- `frontend/tests/portal.spec.ts` (update — full assertions on populated state at `/accounts/acc-1/portal`)
- `frontend/tests/empty-portal.spec.ts` (new — assertions on empty state at `/accounts/acc-empty/portal`)
- `frontend/tests/settings.spec.ts` (new)
- `frontend/tests/new-tag.spec.ts` (new)
- `frontend/tests/new-anchor.spec.ts` (new)
- `frontend/tests/not-found.spec.ts` (new)

## Approach

For each spec, follow the existing pattern in `frontend/tests/homepage.spec.ts`:
- `page.goto('<route>')`
- `await expect(page.getByRole(...))` for headings
- `await expect(page.getByText(...))` or `getByPlaceholder(...)` for inputs/buttons

Per-spec assertions:
- **homepage** (already shipped in task .3 — verify still green): hero `<h1>` "HALO — dementia patient tracking & assistance" visible, "Log in" CTA link visible, "Create account" CTA link visible. The marketing-variant navbar's "Login"/"Register" links are tested implicitly via `getByRole('link', { name: 'Log in' })` matching the CTA — separate navbar-link assertions are not required.
- **auth** (already shipped in task .3 — verify still green): Login spec asserts `<h1>` "Log in", Email + Password inputs, "Log in" submit button. Register spec asserts `<h1>` "Create account", every Account field by label (email, password, patient_name, patient_age, patient_diagnosis_stage, patient_notes, "Caretaker name (optional)", "Caretaker email (optional)"), `required` attribute on the six mandatory fields, no `required` on caretaker fields, and the "Create account" submit button.
- **portal (existing file, expand from task .2's minimal update):** at `/accounts/acc-1/portal`, both tables render with at least one row each; "Add tag" and "Add anchor" CTAs present
- **empty-portal (new):** at `/accounts/acc-empty/portal`, empty-state UI for both lists is visible (e.g., "No tags yet" + "No anchors yet" text). This validates Task .4's empty-state requirement (R9) without source edits
- **settings:** at `/accounts/acc-1/settings`, form renders with email field pre-filled from fixture
- **new-tag:** at `/accounts/acc-1/tags/new`, label input + Submit button visible
- **new-anchor:** at `/accounts/acc-1/anchors/new`, label input + visibility radio + Submit button visible
- **not-found:** at `/some-bogus-route`, "Page not found" text visible

## Investigation targets

**Required:**
- `frontend/tests/homepage.spec.ts` — existing pattern to clone
- `frontend/tests/auth.spec.ts` — existing file, will be updated (verified to exist)
- `frontend/tests/portal.spec.ts` — existing file, updated minimally in task .2; expand here
- `frontend/playwright.config.ts` — confirms `webServer:` block auto-starts dev server
- https://playwright.dev/docs/locators — current locator best practices

**Optional:**
- `frontend/src/App.tsx` — confirm exact route paths used in `goto()`
- `frontend/src/mocks/data.ts` — check known fixture row labels for assertion text

## Design context

n/a (test code, not UI).

## Acceptance

- [ ] `npm run test:e2e` (or `npx playwright test`) passes from `frontend/`
- [ ] Every route in the epic has at least one passing smoke spec
- [ ] Empty-portal state at `/accounts/acc-empty/portal` has its own passing spec (no source edits required to reach it)
- [ ] No interaction tests (no `.click()` followed by assertions on changed state)
- [ ] Existing specs (homepage, auth) verified still green — already updated in task .3; portal expanded from task .2's minimal update
- [ ] `npm run build` and `tsc --noEmit` still clean (test files compile)

## Done summary
Added Playwright smoke specs for every route — expanded portal.spec.ts to populated-state assertions, plus new specs for empty-portal (acc-empty), settings, new-tag, new-anchor, and not-found. New-tag/new-anchor specs use a non-default accountId and assert the Cancel link's href to lock in useParams() round-tripping. Codex review verdict: SHIP.
## Evidence
- Commits: f5158331b82738ab1b756b8283ea0ba8f0e80058, 8b75b273092a075b65748dc1b478e25113c47568
- Tests: docker run --rm --network host -v $PWD:/work -w /work --user $(id -u):$(id -g) -e HOME=/tmp mcr.microsoft.com/playwright:v1.59.1-jammy npx playwright test (9 passed), docker run --rm -v $PWD:/work -w /work --user $(id -u):$(id -g) -e HOME=/tmp node:20-alpine npx --no-install tsc --noEmit (exit 0), docker run --rm -v $PWD:/work -w /work --user $(id -u):$(id -g) -e HOME=/tmp node:20-alpine npm run build (exit 0)
- PRs: