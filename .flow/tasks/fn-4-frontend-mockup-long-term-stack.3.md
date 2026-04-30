## Description

Build out the three marketing-facing pages with shadcn components and the clean & minimal style. All three render under the marketing-variant Layout from task .2. **Forms are native `<form>` elements** (no shadcn `Form`, no react-hook-form, no zod — those are explicitly out of scope per the epic).

**Size:** M
**Files:**
- `frontend/src/pages/Home.tsx` (rewrite)
- `frontend/src/pages/Login.tsx` (rewrite)
- `frontend/src/pages/Register.tsx` (rewrite)

## Approach

- **Home:** centered hero block — large headline ("HALO — dementia patient tracking & assistance"), 1–2 sentence subtitle, 3-bullet feature list (e.g., "Track patient location with anchors", "Manage tags for caretakers", "Stay informed with smart notifications"), two prominent CTA buttons → `/login` (primary) and `/register` (secondary). Compose with shadcn `Card` for the feature list or just a `<ul>` with Tailwind utilities.
- **Login:** shadcn `Card` containing a native `<form onSubmit={(e) => e.preventDefault()}>` with shadcn `Input` for email and password, shadcn `Label`s above each, and a primary `Button` "Log in" of type `submit`. Below the card, a small "Need an account? Register" link to `/register`. Submit handler is a no-op.
- **Register:** shadcn `Card` containing a native `<form onSubmit={(e) => e.preventDefault()}>` with all Account fields:
  - Required: `email`, `patient_name`, `patient_age` (number input), `patient_diagnosis_stage` (text), `patient_notes` (textarea — plain `<textarea>` styled to match shadcn Input via the same Tailwind classes), password.
  - Optional: `caretaker_name`, `caretaker_email`. Mark visually with "(optional)" suffix on label.
  Submit `Button` "Create account". Below: "Already have an account? Log in" link to `/login`. Submit handler is a no-op.

Use shadcn `Input` and `Label` components for every field. **Do not use shadcn `Form` (out of scope).**

## Investigation targets

**Required:**
- `frontend/src/components/ui/{button,card,input,label}.tsx` — shadcn components added in task .1
- `backend/accounts/models.py` — Account model field list and types

**Optional:**
- `frontend/src/components/Layout.tsx` — confirm pages don't need to render their own navbar

## Design context

- Style: clean & minimal. Use shadcn neutral theme tokens (`bg-background`, `text-foreground`, `text-muted-foreground`).
- Container: `max-w-md` (forms) or `max-w-2xl` (Home hero). Vertical spacing via Tailwind `space-y-*`.
- Buttons: shadcn defaults. Primary CTA = default variant. Secondary = `variant="outline"`.
- Forms are vertical, labels above inputs, `space-y-4` between fields.
- Submit buttons should be `type="submit"` even though handlers are no-ops, so keyboard Enter still works visually.

## Acceptance

- [ ] Home page renders headline, subtitle, 3-bullet features, two CTAs
- [ ] Login form has email + password inputs + Submit button (`type="submit"`, no-op handler)
- [ ] Register form has all Account fields (patient_* required, caretaker_* optional, password) + Submit button
- [ ] All three pages use shadcn `Button`, `Card`, `Input`, `Label` (no shadcn `Form`)
- [ ] All render under the marketing-variant Layout (navbar present and showing "Login"/"Register" links)
- [ ] `npm run build` and `tsc --noEmit` clean
- [ ] No regressions to existing Playwright suite

## Done summary
Rewrote Home, Login, and Register pages with shadcn Card/Input/Label/Button under the marketing-variant Layout — Home gets a hero plus dual CTAs; Login and Register use native <form> (no shadcn Form/RHF/zod) with no-op submits, real <h1> page headings, `required` on every mandatory Account field, and a `patient_notes` textarea styled to mirror the shipped shadcn Input. Updated the homepage and auth Playwright specs to match the new copy and to lock in the required/optional Register contract; the full suite (4 specs), `tsc --noEmit`, and `vite build` are all green.
## Evidence
- Commits: 704b8cb8adaa84af509c91d8637bd22cb6f876f2, f2aa31dca477d5132fd0de54597ad3746f818003
- Tests: docker run --rm -v $PWD:/app -w /app node:20-alpine sh -lc 'npm install && npx tsc --noEmit && npx vite build', docker run --rm -v $PWD:/app -w /app mcr.microsoft.com/playwright:v1.59.1-jammy sh -lc 'npx playwright test'
- PRs: