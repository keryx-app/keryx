import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Generating a summary mutates persistent per-user state (the `summaries`
// table, User.last_seen_at) and this file also mutes every tag for its user
// -- like e2e/news-groups.spec.ts -- so it registers its own user rather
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

const completeOnboarding = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(testEmail);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/onboarding\/topics$/);
  await page.getByRole('button', { name: 'Skip for now' }).click();
  await expect(page).toHaveURL(/\/news$/);
};

// Muting every tag makes the summary's candidate window empty regardless of
// what's seeded -- generate_summary_content then skips the LLM call
// entirely (see backend/api/services/summaries.py) and the summary
// completes straight to the empty-window state. That keeps this file fast
// and deterministic without depending on a real Anthropic API key (CI's is
// a placeholder -- see .github/workflows/continuous-deployment.yml).
const muteAllTags = async (page: Page) => {
  const response = await page.request.get('/api/users/me/tags');
  const { tags } = (await response.json()) as { tags: { id: string }[] };
  const preferences = tags.map((tag) => ({
    tag_id: tag.id,
    preference: 'muted',
  }));
  await page.request.put('/api/users/me/tags', { data: { preferences } });
};

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(testEmail);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
};

test.describe('news summary digest', () => {
  test.beforeAll(async ({ browser }) => {
    testEmail = `e2e-news-summary-${randomUUID()}@example.com`;
    const page = await browser.newPage();
    await register(page, testEmail);
    await completeOnboarding(page);
    await muteAllTags(page);
    await page.close();
  });

  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('shows the Generate summary control when no summary exists yet', async ({
    page,
  }) => {
    await expect(
      page.getByText('Catch up on the latest news'),
    ).toBeVisible();
    await expect(page.getByText('No summary generated yet')).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Generate summary' }),
    ).toBeVisible();
  });

  test('generating completes automatically over SSE, without a reload, to the empty-window state', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Generate summary' }).click();

    // The button disappears the moment the card flips to its pending/
    // loading state -- the same card, no navigation involved.
    await expect(
      page.getByRole('button', { name: 'Generate summary' }),
    ).not.toBeVisible();
    await expect(
      page.getByText('Catch up on the latest news'),
    ).toBeVisible();

    // No candidates in this user's window (every tag is muted), so
    // generation skips the LLM call and completes almost immediately --
    // this only needs to wait on the real Inngest run + the SSE message
    // round-trip, not an LLM response. A generous timeout absorbs CI's
    // shared-worker slowness (see playwright.config.ts's workers comment)
    // without masking a genuinely broken realtime path.
    await expect(
      page.getByText('Nothing new since your last visit.'),
    ).toBeVisible({ timeout: 20_000 });
  });

  test('a completed summary persists across a reload', async ({ page }) => {
    await page.getByRole('button', { name: 'Generate summary' }).click();
    await expect(
      page.getByText('Nothing new since your last visit.'),
    ).toBeVisible({ timeout: 20_000 });

    await page.reload();

    await expect(
      page.getByText('Nothing new since your last visit.'),
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Generate summary' }),
    ).not.toBeVisible();
  });
});
