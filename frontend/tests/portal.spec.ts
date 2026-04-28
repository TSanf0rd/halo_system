import { test, expect } from '@playwright/test';

test('client portal loads', async ({ page }) => {
  await page.goto('/client');
  await expect(page.getByText('Client Portal')).toBeVisible();
});

test('tag management loads', async ({ page }) => {
  await page.goto('/tags');
  await expect(page.getByText('Tag & Anchor Management')).toBeVisible();
});