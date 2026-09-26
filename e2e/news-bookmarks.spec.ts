import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Bookmarking mutates persistent per-user state (the `bookmarks` table), so
// -- like e2e/news-voting.spec.ts -- this file registers its own user
// rather than sharing the read-only seeded fixture, keeping it isolated
// from the chromium/firefox/webkit projects `just e2e` runs in parallel.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;
let testEmail: string;

const register = async (page: Page, email: string) => {
  await page.goto('/auth/signup');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(
    page.getByText('Account created. You can now log in.'),
  ).toBeVisible();
  // No inbox is available in e2e to click a real verification link, so this
  // obtains a real verification token via the test-only /testing endpoint
  // and posts it to the real /auth/verify (see
  // docs/superpowers/plans/2026-09-26-email-verification.md).
  const tokenResponse = await page.request.post(
    '/api/testing/users/verification-token',
    { headers: { 'X-API-Key': ADMIN_API_KEY }, data: { email } },
  );
  const { token } = await tokenResponse.json();
  await page.request.post('/api/auth/verify', { data: { token } });
};

// A freshly registered user is redirected to /onboarding/topics on first
// login. Clear it once (via "Skip for now") so every later login() in this
// file lands straight on /news, the way it did before onboarding existed.
const completeOnboarding = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(testEmail);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/onboarding\/topics$/);
  await page.getByRole('button', { name: 'Skip for now' }).click();
  await expect(page).toHaveURL(/\/news$/);
};

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(testEmail);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See news-voting.spec.ts's login() for why this waits on the feed
  // heading rather than just the URL.
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
};

test.describe('news bookmarks', () => {
  test.beforeAll(async ({ browser }) => {
    testEmail = `e2e-news-bookmarks-${randomUUID()}@example.com`;
    const page = await browser.newPage();
    await register(page, testEmail);
    await completeOnboarding(page);
    await page.close();
  });

  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  // The inactive tab's panel can briefly remain mounted (and thus
  // queryable) right after switching tabs, so a bare page.getByRole
  // ('listitem') can match the same-titled entry in both panels at once.
  // Scoping to the panel by its accessible name (inherited from its tab
  // via aria-labelledby) keeps every lookup unambiguous regardless of
  // that unmount timing.
  const recentPanel = (page: Page) =>
    page.getByRole('tabpanel', { name: 'Recent news' });
  const bookmarkedPanel = (page: Page) =>
    page.getByRole('tabpanel', { name: /^Bookmarked/ });

  test('bookmarking an entry colours the icon gold, survives a reload, and adds it to the Bookmarked tab', async ({
    page,
  }) => {
    const firstItem = recentPanel(page).getByRole('listitem').first();
    await expect(firstItem).toBeVisible();
    const title = (
      (await firstItem.getByRole('link').textContent()) ?? ''
    ).trim();

    const bookmarkButton = firstItem.getByRole('button', {
      name: 'Add bookmark',
    });
    await bookmarkButton.click();
    const removeButton = firstItem.getByRole('button', {
      name: 'Remove bookmark',
    });
    await expect(removeButton).toHaveAttribute('aria-pressed', 'true');
    await expect(removeButton).toHaveCSS('color', 'rgb(199, 172, 132)');

    await page.reload();
    const item = recentPanel(page)
      .getByRole('listitem')
      .filter({ hasText: title })
      .first();
    await expect(
      item.getByRole('button', { name: 'Remove bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true');

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    await expect(
      bookmarkedPanel(page).getByRole('listitem').filter({ hasText: title }),
    ).toBeVisible();
  });

  test('removing a bookmark from Recent news clears the icon and removes it from the Bookmarked tab', async ({
    page,
  }) => {
    // A different row than the test above, so the two can run in parallel
    // without fighting over the same entry's bookmark.
    const row = recentPanel(page).getByRole('listitem').nth(1);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();

    await row.getByRole('button', { name: 'Add bookmark' }).click();
    const removeButton = row.getByRole('button', { name: 'Remove bookmark' });
    await expect(removeButton).toHaveAttribute('aria-pressed', 'true');

    await removeButton.click();
    await expect(
      row.getByRole('button', { name: 'Add bookmark' }),
    ).toHaveAttribute('aria-pressed', 'false');

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    await expect(
      bookmarkedPanel(page).getByRole('listitem').filter({ hasText: title }),
    ).toHaveCount(0);
  });

  test('removing a bookmark directly from the Bookmarked tab removes it from that list', async ({
    page,
  }) => {
    const row = recentPanel(page).getByRole('listitem').nth(2);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();
    await row.getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      row.getByRole('button', { name: 'Remove bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true');

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    const bookmarkedRow = bookmarkedPanel(page)
      .getByRole('listitem')
      .filter({ hasText: title });
    await expect(bookmarkedRow).toBeVisible();

    await bookmarkedRow
      .getByRole('button', { name: 'Remove bookmark' })
      .click();
    await expect(
      bookmarkedPanel(page).getByRole('listitem').filter({ hasText: title }),
    ).toHaveCount(0);
  });

  test('the Bookmarked tab shows a count badge matching the number of bookmarks', async ({
    page,
  }) => {
    const rows = recentPanel(page).getByRole('listitem');
    await expect(rows.first()).toBeVisible();

    await rows.nth(3).getByRole('button', { name: 'Add bookmark' }).click();
    await expect(page.getByRole('tab', { name: 'Bookmarked 1' })).toBeVisible();

    await rows.nth(4).getByRole('button', { name: 'Add bookmark' }).click();
    await expect(page.getByRole('tab', { name: 'Bookmarked 2' })).toBeVisible();
  });
});
