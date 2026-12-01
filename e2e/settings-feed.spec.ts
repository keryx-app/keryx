import { test, expect, type Page, type TestInfo } from '@playwright/test';

// The Feed tab's Include breaking news switch (KER-265). Each browser
// project logs in as its own pre-seeded account (backend/scripts/seed_user.py),
// and the tests run one at a time because the setting is saved on it.
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-settings-feed-${testInfo.project.name}@keryx.news`;

const BREAKING = /Include breaking news/;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // Wait for the News page itself, not just its URL: the app is still
  // finishing its own redirect to /news, and navigating away before it
  // settles cancels our goto.
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Navigates inside the app, like settings-regions.spec.ts: a page.goto
// straight after login can be cancelled by /news still settling.
const openFeedSettings = async (page: Page) => {
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Topics', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  await page
    .getByRole('navigation', { name: 'Preferences sections' })
    .getByRole('link', { name: 'Feed' })
    .click();
  await expect(
    page.getByRole('heading', { name: 'Feed', level: 2 }),
  ).toBeVisible();
};

const flipAndWaitForSave = async (page: Page) => {
  const saved = page.waitForResponse(
    (response) =>
      response.url().includes('/api/users/me/feed-settings') &&
      response.request().method() === 'PUT',
  );
  await page.getByRole('switch', { name: BREAKING }).click();
  await saved;
};

test.describe.configure({ mode: 'serial' });

test.describe('settings: feed', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await page.request.put('/api/users/me/feed-settings', {
      data: { include_breaking_news: true },
    });
  });

  test('Include breaking news is on by default', async ({ page }) => {
    await openFeedSettings(page);

    await expect(page.getByRole('switch', { name: BREAKING })).toBeChecked();
    await expect(
      page.getByText(/even from regions you don't follow/),
    ).toBeVisible();
  });

  test('turning it off is saved and survives a reload', async ({ page }) => {
    await openFeedSettings(page);

    await flipAndWaitForSave(page);
    await expect(
      page.getByRole('switch', { name: BREAKING }),
    ).not.toBeChecked();

    await page.reload();
    await expect(
      page.getByRole('switch', { name: BREAKING }),
    ).not.toBeChecked();
  });

  test('turning it back on is saved', async ({ page }) => {
    await page.request.put('/api/users/me/feed-settings', {
      data: { include_breaking_news: false },
    });
    await openFeedSettings(page);

    await flipAndWaitForSave(page);
    await page.reload();

    await expect(page.getByRole('switch', { name: BREAKING })).toBeChecked();
  });
});
