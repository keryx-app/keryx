import { test, expect, type Page } from '@playwright/test';

const SEEDED_EMAIL = 'test@keryx.news';
const SEEDED_PASSWORD = '123456';

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(SEEDED_EMAIL);
  await page.getByLabel('Password').fill(SEEDED_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // The homepage redirects a signed-in visitor on to their feed.
  await expect(page).toHaveURL(/\/news$/);
};

test.describe('news', () => {
  test('redirects an unauthenticated user to login with a next param', async ({
    page,
  }) => {
    await page.goto('/news');

    await expect(page).toHaveURL(/\/auth\/login\?next=%2Fnews$/);
  });

  test('does not show the account menu trigger when signed out', async ({
    page,
  }) => {
    await page.goto('/');

    await expect(
      page.getByRole('button', { name: 'Account' }),
    ).not.toBeVisible();
    await expect(page.getByRole('link', { name: 'Sign In' })).toBeVisible();
  });

  test('shows the My Feed item and navigates to /news', async ({ page }) => {
    await login(page);

    await page.getByRole('button', { name: 'Account' }).click();
    await page.getByRole('menuitem', { name: 'My Feed' }).click();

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

  test('redirects a signed-in user from the homepage to their feed', async ({
    page,
  }) => {
    await login(page);

    await page.goto('/');

    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
  });

  test('shows the marketing homepage to a signed-out visitor', async ({
    page,
  }) => {
    await page.goto('/');

    await expect(page).toHaveURL(/\/$/);
    await expect(
      page.getByRole('heading', {
        name: 'The news that matters to you, all in one feed.',
      }),
    ).toBeVisible();
  });
});
