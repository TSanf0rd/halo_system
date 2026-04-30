import { test, expect } from '@playwright/test';

// New-anchor form smoke spec. Uses an arbitrary non-default `accountId` so the
// Cancel-link assertion below catches any regression that hard-codes the
// portal URL instead of round-tripping the route param via `useParams()`.
// Visibility uses a Radix RadioGroup; each item renders with role="radio".
test('new anchor page UI', async ({ page }) => {
  await page.goto('/accounts/acc-xyz/anchors/new');

  await expect(
    page.getByRole('heading', { name: 'Register a new anchor' }),
  ).toBeVisible();

  await expect(page.getByLabel('Label')).toBeVisible();

  // Visibility radios — public is the defaultValue per NewAnchor.tsx.
  await expect(page.getByRole('radio', { name: 'Public' })).toBeVisible();
  await expect(page.getByRole('radio', { name: 'Private' })).toBeVisible();

  await expect(
    page.getByRole('button', { name: 'Create anchor' }),
  ).toBeVisible();
  // Cancel is a Link rendered with button styling via `asChild` — role is
  // "link", not "button". Its href must round-trip the route param so
  // navigation preserves the account.
  const cancel = page.getByRole('link', { name: 'Cancel' });
  await expect(cancel).toBeVisible();
  await expect(cancel).toHaveAttribute('href', '/accounts/acc-xyz/portal');
});
