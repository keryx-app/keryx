import { test, expect, type Page, type TestInfo } from '@playwright/test';

// The Breaking badge and red frame (KER-266). Each browser project logs in
// as its own pre-seeded account (backend/scripts/seed_user.py). The spec
// flags the reader's #1 Top story as breaking through the test-only
// endpoint, as `flag-breaking-updates` would, and clears it afterwards:
// the flag is global, so it's kept on as briefly as possible, and the #1
// story stays #1 when boosted, which keeps other specs' orders stable.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;

const emailFor = (testInfo: TestInfo) =>
  `e2e-breaking-news-${testInfo.project.name}@keryx.news`;

type TopStoryItem = {
  rank: number;
  story_id: string;
  period_updates: { id: string }[];
};

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

const setBreaking = async (page: Page, updateIds: string[], on: boolean) => {
  const response = await page.request.post(
    '/api/testing/story-updates/breaking',
    {
      headers: { 'X-API-Key': ADMIN_API_KEY },
      data: { update_ids: updateIds, is_breaking: on },
    },
  );
  expect(response.status()).toBe(204);
};

const topStoriesPanel = (page: Page) =>
  page.getByRole('tabpanel', { name: 'Top stories' });

let flagged: TopStoryItem | undefined;

test.describe.configure({ mode: 'serial' });

test.describe('breaking news', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await page.request.put('/api/users/me/feed-settings', {
      data: { include_breaking_news: true },
    });
    const response = await page.request.get('/api/top-stories?period=day');
    const { items } = (await response.json()) as { items: TopStoryItem[] };
    const top = items.find((item) => item.rank === 1);
    if (!top) throw new Error('No Top story to flag');
    flagged = top;
    await setBreaking(
      page,
      top.period_updates.map((update) => update.id),
      true,
    );
    await page.close();
  });

  test.afterAll(async ({ browser }) => {
    // Nothing to clear when setup failed before flagging.
    if (!flagged) return;
    const page = await browser.newPage();
    await setBreaking(
      page,
      flagged.period_updates.map((update) => update.id),
      false,
    );
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  test('Top stories frames the breaking story in red with the badge', async ({
    page,
  }) => {
    const story = topStoriesPanel(page).locator('article[data-breaking]');

    await expect(story).toHaveCount(1, { timeout: 15_000 });
    await expect(story.getByText('Breaking')).toBeVisible();
    await expect(story).toHaveCSS('border-top-width', '2px');
  });

  test('All news frames the breaking item with the badge', async ({ page }) => {
    await page.getByRole('tab', { name: 'All news' }).click();
    const item = page.locator('li[data-breaking]');

    // The login rebuilds the feed with the boost in the background, so the
    // item may take a reload to reach the first page.
    await expect(async () => {
      await page.reload();
      await expect(item.first()).toBeVisible({ timeout: 5_000 });
    }).toPass({ timeout: 30_000 });
    await expect(item.first().getByText('Breaking').first()).toBeVisible();
  });

  test('the story page shows the badge on the breaking update', async ({
    page,
  }) => {
    await expect(
      topStoriesPanel(page).getByRole('article').first(),
    ).toBeVisible({ timeout: 15_000 });

    if (!flagged) throw new Error('beforeAll flagged no story');
    await page.goto(`/stories/${flagged.story_id}`);

    await expect(page.getByText('Breaking').first()).toBeVisible();
  });

  test('turning Include breaking news off hides the badge and frame', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Topics', level: 2 }),
    ).toBeVisible({ timeout: 15_000 });
    await page
      .getByRole('navigation', { name: 'Preferences sections' })
      .getByRole('link', { name: 'Feed' })
      .click();
    const saved = page.waitForResponse(
      (response) =>
        response.url().includes('/api/users/me/feed-settings') &&
        response.request().method() === 'PUT',
    );
    await page.getByRole('switch', { name: /Include breaking news/ }).click();
    await saved;

    await page.getByRole('link', { name: /Back to news/ }).click();

    await expect(
      topStoriesPanel(page).getByRole('article').first(),
    ).toBeVisible({ timeout: 15_000 });
    await expect(
      topStoriesPanel(page).locator('article[data-breaking]'),
    ).toHaveCount(0);
    await expect(topStoriesPanel(page).getByText('Breaking')).toHaveCount(0);

    await page.request.put('/api/users/me/feed-settings', {
      data: { include_breaking_news: true },
    });
  });
});
