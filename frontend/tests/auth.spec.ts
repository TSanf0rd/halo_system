import { test, expect } from '@playwright/test';

test('login page UI', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByPlaceholder('Username')).toBeVisible();
  await expect(page.getByPlaceholder('Password')).toBeVisible();
});

test('register page UI', async ({ page }) => {
  await page.goto('/register');
  await expect(page.getByPlaceholder('Email')).toBeVisible();
});