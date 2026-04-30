import { test, expect } from '@playwright/test';

// 404 catch-all from `App.tsx` (`<Route path="*" element={<NotFound />} />`).
// Any unmatched path lands here; we use `/some-bogus-route` per the spec.
test('not-found page UI', async ({ page }) => {
  await page.goto('/some-bogus-route');

  await expect(
    page.getByRole('heading', { name: 'Page not found' }),
  ).toBeVisible();
});
