import { test, expect, type Page } from '@playwright/test';

const SEEDED_EMAIL = 'admin@keryx.news';
const SEEDED_PASSWORD = '123456';

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(SEEDED_EMAIL);
  await page.getByLabel('Password').fill(SEEDED_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/$/);
};

test.describe('news', () => {
  test('redirects an unauthenticated user to login with a next param', async ({
    page,
  }) => {
    await page.goto('/news');

    await expect(page).toHaveURL(/\/auth\/login\?next=%2Fnews$/);
  });

  test('does not show the Open your feed button when signed out', async ({
    page,
  }) => {
    await page.goto('/');

    await expect(
      page.getByRole('button', { name: 'Open your feed' }),
    ).not.toBeVisible();
  });

  test('shows the Open your feed button when signed in and navigates to /news', async ({
    page,
  }) => {
    await login(page);

    await page.getByRole('button', { name: 'Open your feed' }).click();

    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
  });

  test('lets a signed-in user load /news directly', async ({ page }) => {
    await login(page);

    await page.goto('/news');

    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
    await expect(page.getByText('Failed to load news.')).not.toBeVisible();
  });
});
