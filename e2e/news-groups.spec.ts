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

const register = async (page: Page, email: string) => {
  await page.goto('/auth/signup');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(
    page.getByText('Account created. You can now log in.'),
  ).toBeVisible();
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

const muteTopic = async (page: Page, topic: string) => {
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  const group = page.getByRole('radiogroup', { name: topic });
  await group.getByRole('radio', { name: `${topic}: Muted` }).click();
  await page.getByRole('button', { name: 'Save' }).click();
  // The dialog only closes once the save's PATCH round trip resolves (see
  // useTopicPreferences.ts's onSaved), so the default 5s expect timeout can
  // be too tight under CI load across 8 sequential saves -- widen it rather
  // than the whole hook's budget above, which doesn't relax this one.
  await expect(
    page.getByRole('heading', { name: 'Your topics' }),
  ).not.toBeVisible({ timeout: 15_000 });
};

test.describe('news groups', () => {
  test.beforeAll(async ({ browser }) => {
    // Register + onboarding + 8 sequential UI-driven topic mutes routinely
    // exceeds Playwright's default 30s hook timeout on the slower
    // Firefox/WebKit runners -- there's no stuck element, just more
    // sequential setup than the default window allows.
    test.setTimeout(90_000);

    testEmail = `e2e-news-groups-${randomUUID()}@example.com`;
    const page = await browser.newPage();
    await register(page, testEmail);
    await completeOnboarding(page);
    for (const topic of OTHER_TOPICS) {
      await muteTopic(page, topic);
    }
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
