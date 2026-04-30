import { test, expect } from '@playwright/test';

// Populated-state smoke spec. Hits `/accounts/acc-1/portal`, which the mock
// fixture in `src/mocks/data.ts` populates with several tags + anchors. The
// empty-state at `/accounts/acc-empty/portal` has its own spec
// (`empty-portal.spec.ts`) per epic R9.
test('client portal renders populated tags and anchors', async ({ page }) => {
  await page.goto('/accounts/acc-1/portal');

  // App navbar variant — matches `/accounts/*` per the dual-variant nav.
  await expect(page.getByRole('link', { name: 'Portal' })).toBeVisible();

  // Tags section.
  await expect(page.getByRole('heading', { name: 'Tags' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Add tag' })).toBeVisible();
  // At least one fixture row is visible. The first acc-1 tag is "Bedroom Tag".
  await expect(page.getByRole('cell', { name: 'Bedroom Tag' })).toBeVisible();

  // Anchors section.
  await expect(page.getByRole('heading', { name: 'Anchors' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Add anchor' })).toBeVisible();
  // First acc-1 anchor is "Living Room Anchor".
  await expect(
    page.getByRole('cell', { name: 'Living Room Anchor' }),
  ).toBeVisible();
});
