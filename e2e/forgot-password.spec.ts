import { test, expect } from '@playwright/test';

const SEEDED_EMAIL = 'test@keryx.news';

test.describe('forgot password', () => {
  test('shows a link from the login page to the forgot password page', async ({
    page,
  }) => {
    await page.goto('/auth/login');
    await page.getByRole('link', { name: 'Forgot password?' }).click();

    await expect(page).toHaveURL(/\/auth\/forgot-password$/);
    await expect(
      page.getByRole('heading', { name: 'Reset your password' }),
    ).toBeVisible();
  });

  test('requests a reset link for a registered email and shows the confirmation message', async ({
    page,
  }) => {
    await page.goto('/auth/forgot-password');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByRole('button', { name: 'Send reset link' }).click();

    await expect(
      page.getByText(
        'If an account exists for that email, a password reset link has been sent.',
      ),
    ).toBeVisible();
  });

  test('shows the same confirmation message for an email that is not registered', async ({
    page,
  }) => {
    await page.goto('/auth/forgot-password');
    await page
      .getByLabel('Email')
      .fill(`e2e-unregistered-${Date.now()}@example.com`);
    await page.getByRole('button', { name: 'Send reset link' }).click();

    // The backend responds identically whether or not the email is
    // registered, so this page can never be used to discover which emails
    // have accounts.
    await expect(
      page.getByText(
        'If an account exists for that email, a password reset link has been sent.',
      ),
    ).toBeVisible();
  });

  test('shows a validation error and blocks submission for an invalid email', async ({
    page,
  }) => {
    await page.goto('/auth/forgot-password');
    await page.getByLabel('Email').fill('not-an-email');
    await page.getByLabel('Email').press('Tab');

    await expect(page.getByText('Enter a valid email address')).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Send reset link' }),
    ).toBeDisabled();
  });

  test('shows the backend error for an invalid or expired reset token', async ({
    page,
  }) => {
    // No inbox is available in e2e to click a real reset link (see this
    // plan's Task 3 scope note), so this exercises the reset-password
    // page's real error path with a token the backend is guaranteed to
    // reject.
    await page.goto('/auth/reset-password?token=not-a-real-token');
    await page.getByLabel('New password').fill('new-super-secret');
    await page.getByRole('button', { name: 'Reset password' }).click();

    await expect(page.getByText('RESET_PASSWORD_BAD_TOKEN')).toBeVisible();
  });

  test('shows a validation error and blocks submission for a short new password', async ({
    page,
  }) => {
    await page.goto('/auth/reset-password?token=not-a-real-token');
    await page.getByLabel('New password').fill('short');
    await page.getByLabel('New password').press('Tab');

    await expect(
      page.getByText('Password must be at least 8 characters'),
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Reset password' }),
    ).toBeDisabled();
  });
});
