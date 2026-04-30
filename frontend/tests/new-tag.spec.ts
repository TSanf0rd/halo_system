import { test, expect } from '@playwright/test';

// New-tag form smoke spec. Uses an arbitrary non-default `accountId` so the
// Cancel-link assertion below catches any regression that hard-codes the
// portal URL instead of round-tripping the route param via `useParams()`.
test('new tag page UI', async ({ page }) => {
  await page.goto('/accounts/acc-xyz/tags/new');

  await expect(
    page.getByRole('heading', { name: 'Register a new tag' }),
  ).toBeVisible();

  await expect(page.getByLabel('Label')).toBeVisible();
  // Hardware ID label includes a "(optional)" suffix span — match the prefix
  // so the locator is resilient to future formatting tweaks of that suffix.
  await expect(page.getByLabel(/Hardware ID/)).toBeVisible();

  await expect(
    page.getByRole('button', { name: 'Create tag' }),
  ).toBeVisible();
  // Cancel renders as a link (shadcn `asChild` puts the <Link> inside the
  // button styling — accessibility role is "link", not "button"). The href
  // must round-trip the route param so navigation preserves the account.
  const cancel = page.getByRole('link', { name: 'Cancel' });
  await expect(cancel).toBeVisible();
  await expect(cancel).toHaveAttribute('href', '/accounts/acc-xyz/portal');
});
