import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Each test registers its own user (it mutates that user's onboarding flag and
// tag/region preferences), so it runs safely alongside the
// chromium/firefox/webkit projects `just e2e` launches in parallel -- same
// rationale as news-topics.spec.ts.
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

// Bumped timeouts throughout: each wait races the client-side
// redirect/gate chain settling under parallel-worker CPU contention (see
// setTopicPreference in news-topics.spec.ts).
const expectTopicsStep = async (page: Page) => {
  await expect(page).toHaveURL(/\/onboarding\/topics$/, { timeout: 15_000 });
  await expect(
    page.getByRole('heading', { name: 'Choose your topics' }),
  ).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('Step 1 of 2')).toBeVisible();
};

const expectRegionsStep = async (page: Page) => {
  await expect(page).toHaveURL(/\/onboarding\/regions$/, { timeout: 15_000 });
  await expect(
    page.getByRole('heading', { name: 'Choose your regions' }),
  ).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('Step 2 of 2')).toBeVisible();
  // The sections replace "Loading regions…" once /me/regions resolves.
  await expect(
    page.getByRole('heading', { name: 'Alliances', level: 3 }),
  ).toBeVisible({ timeout: 15_000 });
};

const expectNews = async (page: Page) => {
  await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

const level = (page: Page, region: string, name: string) =>
  page.getByRole('button', { name: `${region}: ${name}`, exact: true });

// Area cards start collapsed (same as settings-regions.spec.ts).
const expandArea = async (page: Page, area: string) => {
  const toggle = page.getByRole('button', {
    name: `Toggle ${area}`,
    exact: true,
  });
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') {
    await toggle.click();
  }
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
};

test.describe('two-step onboarding', () => {
  test('a new user goes through topics then regions, and can skip both', async ({
    page,
  }) => {
    const email = `e2e-onboarding-skip-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);

    await expectTopicsStep(page);
    await page.getByRole('button', { name: 'Skip for now' }).click();

    await expectRegionsStep(page);
    await page.getByRole('button', { name: 'Skip for now' }).click();

    await expectNews(page);

    // Onboarding does not reappear on a later visit.
    await page.goto('/news', { timeout: 60_000 });
    await expectNews(page);
  });

  test('leaving after the topics step does not finish onboarding', async ({
    page,
  }) => {
    const email = `e2e-onboarding-leave-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);

    await expectTopicsStep(page);
    await page.getByRole('button', { name: 'Skip for now' }).click();
    await expectRegionsStep(page);

    // Only the regions step completes onboarding, so the gate sends the
    // user back to the first step.
    await page.goto('/news', { timeout: 60_000 });
    await expectTopicsStep(page);
  });

  test('a topic preference set during onboarding persists', async ({
    page,
  }) => {
    const email = `e2e-onboarding-topics-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);
    await expectTopicsStep(page);

    const football = page.getByRole('radiogroup', {
      name: 'Football',
      exact: true,
    });
    await football.getByRole('radio', { name: 'Football: Muted' }).click();
    await page.getByRole('button', { name: 'Save & continue' }).click();

    await expectRegionsStep(page);
    await page.getByRole('button', { name: 'Skip for now' }).click();
    await expectNews(page);

    // Reopen the preferences page and confirm the choice stuck.
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Football', exact: true })
        .getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked({ timeout: 15_000 });
  });

  test('region preferences set during onboarding persist', async ({ page }) => {
    const email = `e2e-onboarding-regions-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);

    await expectTopicsStep(page);
    await page.getByRole('button', { name: 'Skip for now' }).click();
    await expectRegionsStep(page);

    await level(page, 'EU', 'Priority').click();
    await expandArea(page, 'Europe');
    await level(page, 'France', 'Fewer').click();
    await page.getByRole('button', { name: 'Save & finish' }).click();

    await expectNews(page);

    // Reach the Regions tab through the app's own links (see
    // settings-regions.spec.ts's openRegionsTab for why not page.goto()).
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Topics', level: 2 }),
    ).toBeVisible({ timeout: 15_000 });
    await page.getByRole('link', { name: 'Regions', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Alliances', level: 3 }),
    ).toBeVisible({ timeout: 15_000 });

    await expect(level(page, 'EU', 'Priority')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expandArea(page, 'Europe');
    await expect(level(page, 'France', 'Fewer')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });
});
