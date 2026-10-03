import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Every test below mutates persistent per-user state (the rows in
// selected_tags), unlike the rest of the e2e suite. Playwright runs each
// browser as its own "project" in parallel against the same backend (see
// `just e2e`, which runs chromium/firefox/webkit together), so if these tests
// shared the seeded admin fixture the way the read-only specs do, concurrent
// projects would race each other's preference changes. Registering one fresh
// user per project run instead (see beforeAll below) gives each project its
// own isolated preferences -- test.describe.configure({ mode: 'serial' })
// still keeps this file's tests ordered *within* a project, which the tests
// below rely on (each assumes the previous test restored every topic to
// 'Normal').
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;
let testEmail: string;

type Preference = 'Muted' | 'Normal' | 'Priority';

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

// Opens the topics dialog, sets one topic's preference, saves, and waits for
// the dialog to close. Every test that moves a topic off 'Normal' is
// responsible for calling this again to set it back, so this serial file
// leaves the user at the all-'Normal' default for the next test.
const setTopicPreference = async (
  page: Page,
  topic: string,
  preference: Preference,
) => {
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  const group = page.getByRole('radiogroup', { name: topic });
  await expect(group).toBeVisible();
  await group.getByRole('radio', { name: `${topic}: ${preference}` }).click();
  await page.getByRole('button', { name: 'Save' }).click();
  // See news-groups.spec.ts's muteTopic for why this needs a longer-than-
  // default timeout: the dialog only closes once the save's PATCH round
  // trip resolves, which the default 5s expect timeout can miss under load.
  await expect(
    page.getByRole('heading', { name: 'Your topics' }),
  ).not.toBeVisible({ timeout: 15_000 });
};

test.describe.configure({ mode: 'serial' });

test.describe('news topics', () => {
  test.beforeAll(async ({ browser }) => {
    testEmail = `e2e-news-topics-${randomUUID()}@example.com`;
    const page = await browser.newPage();
    await register(page, testEmail);
    await completeOnboarding(page);
    await page.close();
  });

  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('shows a Topics button above the news table', async ({ page }) => {
    await expect(
      page.getByRole('button', { name: 'Topics', exact: true }),
    ).toBeVisible();
  });

  test('lists topics grouped by category, each defaulting to Normal', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics', exact: true }).click();

    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).toBeVisible();

    // Seeded categories, see backend/scripts/data/tags.json.
    await expect(page.getByRole('heading', { name: 'Sports' })).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Technology' }),
    ).toBeVisible();

    const football = page.getByRole('radiogroup', { name: 'Football' });
    await expect(football).toBeVisible();
    await expect(
      football.getByRole('radio', { name: 'Football: Normal' }),
    ).toBeChecked();
    await expect(
      football.getByRole('radio', { name: 'Football: Muted' }),
    ).not.toBeChecked();
  });

  test('by default (nothing muted) the feed shows news from every topic', async ({
    page,
  }) => {
    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);

    // The newest entry of every seeded topic is ~1h old (see
    // backend/scripts/seed_news.py), so all of them sit on page 1.
    await expect(page.getByText('Football update 1')).toBeVisible();
    await expect(page.getByText('Cricket update 1')).toBeVisible();
    await expect(page.getByText('AI update 1')).toBeVisible();
  });

  test('shows topic pills above the news list', async ({ page }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await expect(pills).toBeVisible();
    await expect(
      pills.getByRole('radio', { name: 'All', exact: true }),
    ).toBeChecked();
    await expect(pills.getByRole('radio', { name: 'Football' })).toBeVisible();
    await expect(pills.getByRole('radio', { name: 'Cricket' })).toBeVisible();
    await expect(pills.getByRole('radio', { name: 'AI' })).toBeVisible();
  });

  test('selecting a topic pill filters the feed to that topic', async ({
    page,
  }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await pills.getByRole('radio', { name: 'Football' }).click();

    await expect(page).toHaveURL(/tag=football/);
    await expect(
      page.getByText('Football update 1', { exact: true }),
    ).toBeVisible();
    await expect(page.getByText('Cricket update 1')).not.toBeVisible();
    await expect(page.getByText('AI update 1')).not.toBeVisible();
  });

  test('the selected topic pill survives a reload', async ({ page }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await pills.getByRole('radio', { name: 'Cricket' }).click();
    await expect(
      page.getByText('Cricket update 1', { exact: true }),
    ).toBeVisible();

    await page.reload();

    await expect(page).toHaveURL(/tag=cricket/);
    await expect(
      page
        .getByRole('radiogroup', { name: 'Filter news by topic' })
        .getByRole('radio', { name: 'Cricket' }),
    ).toBeChecked();
    await expect(
      page.getByText('Cricket update 1', { exact: true }),
    ).toBeVisible();
    await expect(page.getByText('Football update 1')).not.toBeVisible();
  });

  test('clicking "All" clears the topic filter', async ({ page }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await pills.getByRole('radio', { name: 'Football' }).click();
    await expect(page.getByText('Cricket update 1')).not.toBeVisible();

    await pills.getByRole('radio', { name: 'All', exact: true }).click();

    await expect(page).not.toHaveURL(/tag=/);
    await expect(page.getByText('Football update 1')).toBeVisible();
    await expect(page.getByText('Cricket update 1')).toBeVisible();
    await expect(page.getByText('AI update 1')).toBeVisible();
  });

  test('a preference change is not applied until Save is clicked', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    const football = page.getByRole('radiogroup', { name: 'Football' });
    await football.getByRole('radio', { name: 'Football: Muted' }).click();
    await expect(
      football.getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked();

    await page.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('button', { name: 'Topics', exact: true }).click();

    await expect(
      page
        .getByRole('radiogroup', { name: 'Football' })
        .getByRole('radio', { name: 'Football: Normal' }),
    ).toBeChecked();
    await page.getByRole('button', { name: 'Close' }).click();
  });

  test('muting a topic hides its entries and the choice survives a reload', async ({
    page,
  }) => {
    await setTopicPreference(page, 'Football', 'Muted');

    await expect(page.getByText('Football update 1')).not.toBeVisible();
    await expect(page.getByText('Cricket update 1')).toBeVisible();

    await page.reload();
    await expect(page.getByText('Cricket update 1')).toBeVisible();
    await expect(page.getByText('Football update 1')).not.toBeVisible();

    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Football' })
        .getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked();
    await page.getByRole('button', { name: 'Close' }).click();

    await setTopicPreference(page, 'Football', 'Normal'); // restore default
  });

  test('setting a topic to Priority persists across a reload', async ({
    page,
  }) => {
    await setTopicPreference(page, 'Cricket', 'Priority');

    await page.reload();
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Cricket' })
        .getByRole('radio', { name: 'Cricket: Priority' }),
    ).toBeChecked();
    await page.getByRole('button', { name: 'Close' }).click();

    await setTopicPreference(page, 'Cricket', 'Normal'); // restore default
  });

  test('loads further pages as the user scrolls (infinite scroll)', async ({
    page,
  }) => {
    // A small viewport keeps the 10 initially-loaded items taller than the
    // window, so the bottom sentinel starts off-screen and only enters view
    // once the test explicitly scrolls, the same way a real user would.
    // (beforeEach already navigated to /news.)
    await page.setViewportSize({ width: 400, height: 500 });

    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(items).toHaveCount(20);

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(items).toHaveCount(30);
  });
});
