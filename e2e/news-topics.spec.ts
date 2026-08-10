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

test.describe('news topics', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('shows a Topics button above the news table', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Topics' })).toBeVisible();
  });

  test('opens a dialog listing every topic grouped by category, none selected by default', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).toBeVisible();

    // Seeded categories, see backend/scripts/data/tags.json. Asserted by
    // name rather than count so this documents the grouping without
    // depending on exactly which/how many tags exist per category.
    await expect(page.getByRole('heading', { name: 'Sports' })).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Technology' }),
    ).toBeVisible();

    // The seeded admin user starts with no tag selections (only news-source
    // subscriptions are seeded, see backend/scripts/seed_user.py), so every
    // switch starts unchecked.
    const switches = page.getByRole('switch');
    // The list populates asynchronously after the dialog opens; count()
    // doesn't wait/retry like expect() does, so wait for it to render first.
    await expect(switches.first()).toBeVisible();
    const total = await switches.count();
    expect(total).toBeGreaterThan(0);

    await expect(
      page.getByText(
        'Toggle a topic to add or remove it from your interests. 0 selected.',
      ),
    ).toBeVisible();
    await expect(switches.first()).not.toBeChecked();
    await expect(switches.last()).not.toBeChecked();
  });

  test('toggling a topic updates the selected count without saving', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics' }).click();

    const switches = page.getByRole('switch');
    await expect(switches.first()).toBeVisible();
    const target = switches.first();
    const targetName = await target.getAttribute('aria-label');

    await target.click();

    await expect(target).toBeChecked();
    await expect(
      page.getByText(
        'Toggle a topic to add or remove it from your interests. 1 selected.',
      ),
    ).toBeVisible();

    // Closing without saving must not persist the change.
    await page.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('button', { name: 'Topics' }).click();

    await expect(
      page.getByRole('switch', { name: targetName! }),
    ).not.toBeChecked();
  });

  test('saving persists the change and it survives a reload', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics' }).click();

    const switches = page.getByRole('switch');
    await expect(switches.first()).toBeVisible();
    const target = switches.first();
    const targetName = await target.getAttribute('aria-label');

    await target.click();
    await page.getByRole('button', { name: 'Save' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).not.toBeVisible();

    await page.reload();
    await page.getByRole('button', { name: 'Topics' }).click();

    await expect(
      page.getByText(
        'Toggle a topic to add or remove it from your interests. 1 selected.',
      ),
    ).toBeVisible();
    await expect(
      page.getByRole('switch', { name: targetName! }),
    ).toBeChecked();

    // Restore the seeded fixture's original (empty) selection.
    await page.getByRole('switch', { name: targetName! }).click();
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).not.toBeVisible();
  });
});
