import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Casting a vote mutates persistent per-user state (the `votes` table), so --
// like e2e/news-topics.spec.ts -- this file registers its own user rather
// than sharing the read-only seeded fixture, keeping it isolated from the
// chromium/firefox/webkit projects `just e2e` runs in parallel.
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
  // The homepage redirects a signed-in visitor on to their feed. Wait for the
  // feed itself to render, not just the URL: the URL flips as soon as the
  // client-side redirect chain (/auth/login -> / -> /news) updates history,
  // but RequireAuth is still resolving the session at that point. Returning
  // mid-transition lets a following page.goto() race the settling navigation,
  // which Firefox/WebKit abort (NS_BINDING_ABORTED / "Frame load interrupted").
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
};

test.describe('news voting', () => {
  test.beforeAll(async ({ browser }) => {
    testEmail = `e2e-news-voting-${randomUUID()}@example.com`;
    const page = await browser.newPage();
    await register(page, testEmail);
    await completeOnboarding(page);
    await page.close();
  });

  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('an upvote colours the arrow, survives a reload, and can flip to a downvote', async ({
    page,
  }) => {
    const firstItem = page.getByRole('listitem').first();
    await expect(firstItem).toBeVisible();
    const title = ((await firstItem.getByRole('link').textContent()) ?? '').trim();

    await firstItem.getByRole('button', { name: 'Upvote' }).click();
    await expect(
      firstItem.getByRole('button', { name: 'Upvote' }),
    ).toHaveAttribute('aria-pressed', 'true');

    await page.reload();
    const item = page
      .getByRole('listitem')
      .filter({ hasText: title })
      .first();
    await expect(item.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    await item.getByRole('button', { name: 'Downvote' }).click();
    await expect(
      item.getByRole('button', { name: 'Downvote' }),
    ).toHaveAttribute('aria-pressed', 'true');
    await expect(item.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
  });

  test('clicking the active arrow again clears the vote, and it stays cleared after a reload', async ({
    page,
  }) => {
    // A different row than the test above, so the two can run in parallel
    // without fighting over the same entry's vote.
    const row = page.getByRole('listitem').nth(1);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();

    const upvote = row.getByRole('button', { name: 'Upvote' });
    await upvote.click();
    await expect(upvote).toHaveAttribute('aria-pressed', 'true');

    await upvote.click();
    await expect(upvote).toHaveAttribute('aria-pressed', 'false');

    await page.reload();
    const item = page.getByRole('listitem').filter({ hasText: title }).first();
    await expect(item.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    await expect(
      item.getByRole('button', { name: 'Downvote' }),
    ).toHaveAttribute('aria-pressed', 'false');
  });
});
