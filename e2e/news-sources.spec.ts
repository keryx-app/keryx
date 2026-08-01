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

test.describe.configure({ mode: 'serial' });

test.describe('news sources', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('shows a Sources button above the news table', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Sources' })).toBeVisible();
  });

  test('opens a dialog listing every source with its current subscription state', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Sources' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your sources' }),
    ).toBeVisible();
    await expect(
      page.getByText(
        'Toggle a source to add or remove it from your feed. 2 selected.',
      ),
    ).toBeVisible();
    await expect(page.getByRole('switch', { name: 'Reuters' })).toBeChecked();
    await expect(
      page.getByRole('switch', { name: 'HackerNews' }),
    ).toBeChecked();
  });

  test('toggling a source updates the selected count without saving', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Sources' }).click();

    await page.getByRole('switch', { name: 'Reuters' }).click();

    await expect(
      page.getByRole('switch', { name: 'Reuters' }),
    ).not.toBeChecked();
    await expect(
      page.getByText(
        'Toggle a source to add or remove it from your feed. 1 selected.',
      ),
    ).toBeVisible();

    // Closing without saving must not persist the change.
    await page.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('button', { name: 'Sources' }).click();

    await expect(page.getByRole('switch', { name: 'Reuters' })).toBeChecked();
  });

  test('saving persists the change and it survives a reload', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Sources' }).click();
    await page.getByRole('switch', { name: 'Reuters' }).click();
    await page.getByRole('button', { name: 'Save' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your sources' }),
    ).not.toBeVisible();

    await page.reload();
    await page.getByRole('button', { name: 'Sources' }).click();

    await expect(
      page.getByText(
        'Toggle a source to add or remove it from your feed. 1 selected.',
      ),
    ).toBeVisible();
    await expect(
      page.getByRole('switch', { name: 'Reuters' }),
    ).not.toBeChecked();
    await expect(
      page.getByRole('switch', { name: 'HackerNews' }),
    ).toBeChecked();

    // Restore the seeded fixture's original subscriptions.
    await page.getByRole('switch', { name: 'Reuters' }).click();
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(
      page.getByRole('heading', { name: 'Your sources' }),
    ).not.toBeVisible();
  });
});
