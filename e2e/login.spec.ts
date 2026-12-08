import { test, expect } from '@playwright/test';

const SEEDED_EMAIL = 'test@keryx.news';
const SEEDED_PASSWORD = '123456';

test.describe('login', () => {
  test('logs in with valid credentials and lands on the news feed', async ({
    page,
  }) => {
    await page.goto('/auth/login');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByLabel('Password').fill(SEEDED_PASSWORD);
    await page.getByRole('button', { name: 'Log in' }).click();

    // Login sends the user to the homepage, which redirects a signed-in
    // visitor on to their feed.
    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
  });

  test('redirects to the next param after a successful login', async ({
    page,
  }) => {
    await page.goto('/auth/login?next=%2Fauth%2Fsignup');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByLabel('Password').fill(SEEDED_PASSWORD);
    await page.getByRole('button', { name: 'Log in' }).click();

    await expect(page).toHaveURL(/\/auth\/signup$/);
  });

  test('ignores an unsafe next param and falls back to the default destination', async ({
    page,
  }) => {
    await page.goto('/auth/login?next=https%3A%2F%2Fevil.example.com');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByLabel('Password').fill(SEEDED_PASSWORD);
    await page.getByRole('button', { name: 'Log in' }).click();

    // Not evil.example.com: the unsafe param is dropped and login falls back
    // to the homepage, which redirects a signed-in visitor to their feed.
    await expect(page).toHaveURL(/\/news$/);
  });

  test('shows the backend error for incorrect credentials', async ({
    page,
  }) => {
    await page.goto('/auth/login');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByLabel('Password').fill('wrong-password');
    await page.getByRole('button', { name: 'Log in' }).click();

    await expect(page.getByText('LOGIN_BAD_CREDENTIALS')).toBeVisible();
  });

  test('shows a validation error and blocks submission for an invalid email', async ({
    page,
  }) => {
    await page.goto('/auth/login');
    await page.getByLabel('Email').fill('not-an-email');
    await page.getByLabel('Email').press('Tab');

    await expect(page.getByText('Enter a valid email address')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Log in' })).toBeDisabled();
  });

  test('shows a validation error and blocks submission for an empty password', async ({
    page,
  }) => {
    await page.goto('/auth/login');
    await page.getByLabel('Email').fill(SEEDED_EMAIL);
    await page.getByLabel('Password').fill('x');
    await page.getByLabel('Password').fill('');

    await expect(page.getByText('Password is required')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Log in' })).toBeDisabled();
  });

  test('says what Keryx is and links to sign up and back', async ({ page }) => {
    await page.goto('/auth/login');
    await expect(
      page
        .getByRole('region', { name: 'About Keryx' })
        .getByText('The news that matters to you, all in one feed.'),
    ).toBeVisible();

    await page.getByRole('link', { name: 'Create an account' }).click();
    await expect(page).toHaveURL(/\/auth\/signup$/);
    await expect(
      page.getByRole('heading', { name: 'Create an account' }),
    ).toBeVisible();

    await page.getByRole('link', { name: 'Log in' }).click();
    await expect(page).toHaveURL(/\/auth\/login$/);
    await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible();
  });
});
