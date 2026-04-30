import { test, expect } from '@playwright/test';

test('homepage loads with hero and CTAs', async ({ page }) => {
  await page.goto('/');
  await expect(
    page.getByRole('heading', {
      name: /HALO — dementia patient tracking & assistance/i,
    }),
  ).toBeVisible();
  await expect(page.getByRole('link', { name: 'Log in' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Create account' })).toBeVisible();
});
