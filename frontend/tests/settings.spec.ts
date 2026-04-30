import { test, expect } from '@playwright/test';

// Settings smoke spec — the form pre-fills from the `acc-1` mock fixture, so
// asserting `defaultValue`s lines up with what's in `src/mocks/data.ts`.
test('settings page UI', async ({ page }) => {
  await page.goto('/accounts/acc-1/settings');

  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible();

  // Email is pre-filled from the acc-1 fixture. `exact: true` disambiguates
  // from the "Caretaker email (optional)" field below.
  const email = page.getByLabel('Email', { exact: true });
  await expect(email).toBeVisible();
  await expect(email).toHaveValue('jane.doe@example.com');

  // Patient + caretaker fields render.
  await expect(page.getByLabel('Patient name')).toHaveValue('Jane Doe');
  await expect(page.getByLabel('Patient age')).toHaveValue('72');
  await expect(page.getByLabel('Patient diagnosis stage')).toHaveValue(
    'moderate',
  );
  // Patient notes is a textarea — `toHaveValue` covers both render + prefill.
  await expect(page.getByLabel('Patient notes')).toHaveValue(
    'Tends to wander after dinner. Calmest with classical music. Daughter visits Sundays.',
  );
  await expect(page.getByLabel('Caretaker name (optional)')).toHaveValue(
    'Robert Doe',
  );
  await expect(page.getByLabel('Caretaker email (optional)')).toHaveValue(
    'robert.doe@example.com',
  );

  await expect(
    page.getByRole('button', { name: 'Save changes' }),
  ).toBeVisible();
});
