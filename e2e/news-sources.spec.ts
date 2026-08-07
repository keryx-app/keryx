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

    // The seeded admin user starts subscribed to every source (see
    // backend/scripts/seed_user.py), so the selected count always equals
    // the total number of sources. Asserted by count rather than a
    // hardcoded number/name so this doesn't drift as seed data changes.
    const switches = page.getByRole('switch');
    // The list populates asynchronously after the dialog opens; count()
    // doesn't wait/retry like expect() does, so wait for it to render first.
    await expect(switches.first()).toBeVisible();
    const total = await switches.count();

    await expect(
      page.getByText(
        `Toggle a source to add or remove it from your feed. ${total} selected.`,
      ),
    ).toBeVisible();
    await expect(switches.first()).toBeChecked();
    await expect(switches.last()).toBeChecked();
  });

  test('toggling a source updates the selected count without saving', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Sources' }).click();

    const switches = page.getByRole('switch');
    await expect(switches.first()).toBeVisible();
    const total = await switches.count();
    const target = switches.first();
    const targetName = await target.getAttribute('aria-label');

    await target.click();

    await expect(target).not.toBeChecked();
    await expect(
      page.getByText(
        `Toggle a source to add or remove it from your feed. ${total - 1} selected.`,
      ),
    ).toBeVisible();

    // Closing without saving must not persist the change.
    await page.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('button', { name: 'Sources' }).click();

    await expect(
      page.getByRole('switch', { name: targetName! }),
    ).toBeChecked();
  });

  test('saving persists the change and it survives a reload', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Sources' }).click();

    const switches = page.getByRole('switch');
    await expect(switches.first()).toBeVisible();
    const total = await switches.count();
    const target = switches.first();
    const targetName = await target.getAttribute('aria-label');

    await target.click();
    await page.getByRole('button', { name: 'Save' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your sources' }),
    ).not.toBeVisible();

    await page.reload();
    await page.getByRole('button', { name: 'Sources' }).click();

    await expect(
      page.getByText(
        `Toggle a source to add or remove it from your feed. ${total - 1} selected.`,
      ),
    ).toBeVisible();
    await expect(
      page.getByRole('switch', { name: targetName! }),
    ).not.toBeChecked();

    // Restore the seeded fixture's original subscriptions.
    await page.getByRole('switch', { name: targetName! }).click();
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(
      page.getByRole('heading', { name: 'Your sources' }),
    ).not.toBeVisible();
  });
});
