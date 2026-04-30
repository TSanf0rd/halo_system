import { test, expect } from '@playwright/test';

test('login page UI', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible();
  await expect(page.getByLabel('Email')).toBeVisible();
  await expect(page.getByLabel('Password')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible();
});

test('register page UI', async ({ page }) => {
  await page.goto('/register');
  await expect(page.getByRole('heading', { name: 'Create account' })).toBeVisible();

  const email = page.getByLabel('Email', { exact: true });
  const password = page.getByLabel('Password');
  const patientName = page.getByLabel('Patient name');
  const patientAge = page.getByLabel('Patient age');
  const patientDiagnosis = page.getByLabel('Patient diagnosis stage');
  const patientNotes = page.getByLabel('Patient notes');
  const caretakerName = page.getByLabel('Caretaker name (optional)');
  const caretakerEmail = page.getByLabel('Caretaker email (optional)');

  // All fields render
  for (const field of [
    email,
    password,
    patientName,
    patientAge,
    patientDiagnosis,
    patientNotes,
    caretakerName,
    caretakerEmail,
  ]) {
    await expect(field).toBeVisible();
  }

  // Required fields per Account model + spec
  for (const field of [
    email,
    password,
    patientName,
    patientAge,
    patientDiagnosis,
    patientNotes,
  ]) {
    await expect(field).toHaveAttribute('required', '');
  }

  // Caretaker fields are optional
  for (const field of [caretakerName, caretakerEmail]) {
    await expect(field).not.toHaveAttribute('required', /.*/);
  }

  await expect(page.getByRole('button', { name: 'Create account' })).toBeVisible();
});
