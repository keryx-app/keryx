import { test, expect, type Page } from '@playwright/test';

const NON_SUPERUSER_EMAIL = 'test@keryx.news';
const NON_SUPERUSER_PASSWORD = '123456';
const SUPERUSER_EMAIL = 'admin@keryx.news';
const SUPERUSER_PASSWORD = '123456';

const login = async (page: Page, email: string, password: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/$/);
};

test.describe('admin access control', () => {
  test('redirects an unauthenticated user to login with a next param', async ({
    page,
  }) => {
    await page.goto('/admin');

    await expect(page).toHaveURL(/\/auth\/login\?next=%2Fadmin$/);
  });

  test('redirects a signed-in non-superuser away from /admin', async ({
    page,
  }) => {
    await login(page, NON_SUPERUSER_EMAIL, NON_SUPERUSER_PASSWORD);

    await page.goto('/admin');

    await expect(page).toHaveURL(/\/news$/);
    await expect(
      page.getByRole('heading', { name: 'Admin' }),
    ).not.toBeVisible();
  });

  test('does not show the Admin interface button in the navbar for a non-superuser', async ({
    page,
  }) => {
    await login(page, NON_SUPERUSER_EMAIL, NON_SUPERUSER_PASSWORD);

    await expect(
      page.getByRole('link', { name: 'Admin interface' }),
    ).not.toBeVisible();
  });

  test('shows the Admin interface button for a superuser and navigates to /admin', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);

    await page.getByRole('link', { name: 'Admin interface' }).click();

    await expect(page).toHaveURL(/\/admin$/);
    await expect(page.getByRole('heading', { name: 'Admin' })).toBeVisible();
  });
});

test.describe('admin dashboard', () => {
  test('lets a superuser load /admin directly and see both stats sections', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);

    await page.goto('/admin');

    await expect(
      page.getByRole('heading', { name: 'Tagging health' }),
    ).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'News sources' }),
    ).toBeVisible();
    await expect(page.getByText('Failed to load')).toHaveCount(0);
    await expect(page.getByText('BBC News - World')).toBeVisible();
  });

  test('filters tagging health by a date range', async ({ page }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);
    await page.goto('/admin');
    await expect(
      page.getByRole('heading', { name: 'Tagging health' }),
    ).toBeVisible();

    await page.getByLabel('Start date').fill('2020-01-01');
    await page.getByLabel('End date').fill('2020-01-31');

    await expect(
      page.getByText('Showing 2020-01-01 to 2020-01-31'),
    ).toBeVisible();
  });
});
