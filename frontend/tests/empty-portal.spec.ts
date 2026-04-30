import { test, expect } from '@playwright/test';

// `acc-empty` is the documented fixture id whose tags/anchors arrays are empty
// (see `src/mocks/data.ts`). Hitting this URL exercises the empty-state UI
// without any source edits — that's epic R9.
test('empty portal renders empty-state CTAs for tags and anchors', async ({
  page,
}) => {
  await page.goto('/accounts/acc-empty/portal');

  // Section headings still render — empty state lives inside each section.
  await expect(page.getByRole('heading', { name: 'Tags' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Anchors' })).toBeVisible();

  // Empty-state copy from `ClientPortal.tsx`.
  await expect(page.getByText('No tags yet')).toBeVisible();
  await expect(page.getByText('No anchors yet')).toBeVisible();

  // Empty-state CTAs link to the `/new` form pages.
  await expect(
    page.getByRole('link', { name: 'Add your first tag' }),
  ).toBeVisible();
  await expect(
    page.getByRole('link', { name: 'Add your first anchor' }),
  ).toBeVisible();
});
