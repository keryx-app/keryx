import { test, expect } from '@playwright/test';

const SEEDED_EMAIL = 'admin@keryx.news';

test.describe('registration', () => {
  test('registers a new user with valid credentials', async ({ page }) => {
    const email = `e2e-${Date.now()}@example.com`;

    await page.goto('/auth/signup');
    await page.getByLabel('Email').fill(email);
    await page.getByLabel('Password').fill('super-secret-1');
    await page.getByRole('button', { name: 'Sign up' }).click();

    await expect(
      page.getByText('Account created. You can now log in.'),
    ).toBeVisible();
  });

  test('shows the backend error when the email is already registered', async ({
    page,
  }) => {
    await page.goto('/auth/signup');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByLabel('Password').fill('super-secret-1');
    await page.getByRole('button', { name: 'Sign up' }).click();

    await expect(page.getByText('REGISTER_USER_ALREADY_EXISTS')).toBeVisible();
  });

  test('shows a validation error and blocks submission for an invalid email', async ({
    page,
  }) => {
    await page.goto('/auth/signup');
    await page.getByLabel('Email').fill('not-an-email');
    await page.getByLabel('Email').press('Tab');

    await expect(page.getByText('Enter a valid email address')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sign up' })).toBeDisabled();
  });

  test('shows a validation error and blocks submission for a short password', async ({
    page,
  }) => {
    await page.goto('/auth/signup');
    await page.getByLabel('Password').fill('short');
    await page.getByLabel('Password').press('Tab');

    await expect(
      page.getByText('Password must be at least 8 characters'),
    ).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sign up' })).toBeDisabled();
  });
});
