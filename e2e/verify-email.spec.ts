import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;

const register = async (page: Page, email: string) => {
  await page.goto('/auth/signup');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(
    page.getByText('Account created. You can now log in.'),
  ).toBeVisible();
};

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
};

test.describe('email verification', () => {
  test('redirects a freshly registered, unverified user to the verify-email page on login', async ({
    page,
  }) => {
    const email = `e2e-verify-gate-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);

    await expect(page).toHaveURL(/\/auth\/verify-email$/);
    await expect(
      page.getByRole('heading', { name: 'Verify your email' }),
    ).toBeVisible();
    await expect(page.getByText(email)).toBeVisible();
  });

  test('resending shows a confirmation message', async ({ page }) => {
    const email = `e2e-verify-resend-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);
    await expect(page).toHaveURL(/\/auth\/verify-email$/);

    await page.getByRole('button', { name: 'Resend verification email' }).click();

    await expect(page.getByText('Verification email sent.')).toBeVisible();
  });

  test('shows the backend error for an invalid or expired verification token', async ({
    page,
  }) => {
    // No inbox is available in e2e to click a real verification link, so
    // this exercises /auth/verify's real error path with a token the
    // backend is guaranteed to reject.
    await page.goto('/auth/verify?token=not-a-real-token');

    await expect(page.getByText('VERIFY_USER_BAD_TOKEN')).toBeVisible();
  });

  test('lets a verified user reach the app', async ({ page }) => {
    const email = `e2e-verify-passthrough-${randomUUID()}@example.com`;
    await register(page, email);
    const tokenResponse = await page.request.post(
      '/api/testing/users/verification-token',
      { headers: { 'X-API-Key': ADMIN_API_KEY }, data: { email } },
    );
    const { token } = await tokenResponse.json();
    await page.request.post('/api/auth/verify', { data: { token } });

    await login(page, email);

    await expect(page).toHaveURL(/\/onboarding\/topics$/);
  });
});
