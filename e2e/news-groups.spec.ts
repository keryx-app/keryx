import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Isolates this file's tag-preference mutations from the read-only shared
// fixture user, the same way e2e/news-topics.spec.ts does.
const TEST_PASSWORD = 'super-secret-1';
let testEmail: string;

// Every seeded topic except AI (see backend/scripts/seed_news.py's
// SEED_NEWS_ENTRIES) -- muted so the feed's first page is exactly AI's 7
// items: the 6 remaining standalone entries plus the 1 group seeded by
// backend/scripts/seed_news_groups.py.
const OTHER_TOPICS = [
  'Football',
  'Cricket',
  'Motorsport',
  'US Politics',
  'Middle East',
  'Markets And Finance',
  'Health And Medicine',
  'Media And Culture',
];

const GROUP_TITLE = 'AI and the future of work';

const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;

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

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(testEmail);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
};

// Muting is only setup here -- it's exercised for real by
// news-topics.spec.ts's own UI-driven tests -- so this goes straight
// through the API (sharing the page's auth cookie via page.request)
// rather than driving the topics dialog 8 times in a row, which used to
// make this file's beforeAll routinely flirt with Playwright's hook
// timeout under CI load.
const muteOtherTopics = async (page: Page) => {
  const response = await page.request.get('/api/users/me/tags');
  const { tags } = (await response.json()) as {
    tags: { id: string; title: string }[];
  };
  const preferences = tags
    .filter((tag) => OTHER_TOPICS.includes(tag.title))
    .map((tag) => ({ tag_id: tag.id, preference: 'muted' }));
  await page.request.put('/api/users/me/tags', { data: { preferences } });
};

test.describe('news groups', () => {
  test.beforeAll(async ({ browser }) => {
    testEmail = `e2e-news-groups-${randomUUID()}@example.com`;
    const page = await browser.newPage();
    await register(page, testEmail);
    await completeOnboarding(page);
    await muteOtherTopics(page);
    await page.close();
  });

  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('shows the group title and source count', async ({ page }) => {
    await expect(
      page.getByRole('button', { name: new RegExp(GROUP_TITLE) }),
    ).toBeVisible();
    await expect(page.getByText('2 sources')).toBeVisible();
  });

  test('is expanded by default, showing its member entries', async ({
    page,
  }) => {
    await expect(page.getByText('AI update 7')).toBeVisible();
    await expect(page.getByText('AI update 8')).toBeVisible();
  });

  test('collapses and re-expands its member entries on click', async ({
    page,
  }) => {
    const trigger = page.getByRole('button', {
      name: new RegExp(GROUP_TITLE),
    });

    await trigger.click();
    await expect(trigger).toHaveAttribute('aria-expanded', 'false');
    await expect(page.getByText('AI update 7')).not.toBeVisible();
    await expect(page.getByText('AI update 8')).not.toBeVisible();

    await trigger.click();
    await expect(trigger).toHaveAttribute('aria-expanded', 'true');
    await expect(page.getByText('AI update 7')).toBeVisible();
    await expect(page.getByText('AI update 8')).toBeVisible();
  });
});
