import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Each test registers its own user (it mutates that user's onboarding flag and
// tag preferences), so it runs safely alongside the chromium/firefox/webkit
// projects `just e2e` launches in parallel -- same rationale as
// news-topics.spec.ts.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;

const register = async (page: Page, email: string) => {
  await page.goto('/auth/signup');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Sign up' }).click();
  // See setTopicPreference in news-topics.spec.ts for why this needs a
  // longer-than-default timeout under parallel-worker CPU contention.
  await expect(
    page.getByText('Account created. You can now log in.'),
  ).toBeVisible({ timeout: 15_000 });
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

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
};

test.describe('topic onboarding', () => {
  test('a new user is sent to onboarding on first login and can skip', async ({
    page,
  }) => {
    const email = `e2e-onboarding-skip-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);

    // Bumped timeouts below: each races the client-side redirect/gate chain
    // settling (login -> onboarding check -> /onboarding/topics, or a fresh
    // full page load), which the default 5s/30s timeouts can miss under
    // parallel-worker CPU contention (see setTopicPreference in
    // news-topics.spec.ts for the same rationale).
    await expect(page).toHaveURL(/\/onboarding\/topics$/, { timeout: 15_000 });
    await expect(
      page.getByRole('heading', { name: 'Choose your topics' }),
    ).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: 'Skip for now' }).click();
    await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
      timeout: 15_000,
    });

    // Onboarding does not reappear on a later visit.
    await page.goto('/news', { timeout: 60_000 });
    await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('a preference set during onboarding persists to the feed', async ({
    page,
  }) => {
    const email = `e2e-onboarding-save-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);
    await expect(page).toHaveURL(/\/onboarding\/topics$/, { timeout: 15_000 });

    const football = page.getByRole('radiogroup', {
      name: 'Football',
      exact: true,
    });
    await football.getByRole('radio', { name: 'Football: Muted' }).click();
    await page.getByRole('button', { name: 'Save & continue' }).click();

    await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });

    // Reopen the preferences page and confirm the choice stuck. Bumped
    // timeout below: races the page's data fetch under parallel-worker CPU
    // contention (see setTopicPreference in news-topics.spec.ts for the
    // same rationale).
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Football', exact: true })
        .getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked({ timeout: 15_000 });
  });
});
