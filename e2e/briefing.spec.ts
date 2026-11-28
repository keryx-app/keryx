import {
  test,
  expect,
  type Page,
  type Response,
  type TestInfo,
} from '@playwright/test';

// The Briefing mutates per-user state (the reader's briefings and
// topic preferences), so this file logs in as a dedicated,
// pre-seeded fixture account per browser project (see
// backend/scripts/seed_user.py), like news-bookmarks.spec.ts. The shared
// story candidates come from backend/scripts/seed_briefing.py.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;
const PROJECTS = ['chromium', 'firefox', 'webkit'];

const emailFor = (testInfo: TestInfo) =>
  `e2e-briefing-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Seeded stories each have one publisher, so none is big enough for Lead or
// Around the world. A Priority topic is what puts expandable stories in
// "Your topics". Changing it rebuilds the briefing straight away.
const prioritisePolitics = async (page: Page) => {
  const response = await page.request.get('/api/users/me/tags');
  if (!response.ok()) {
    throw new Error(`GET /api/users/me/tags failed: ${response.status()}`);
  }
  const { tags } = (await response.json()) as {
    tags: { id: string; title: string }[];
  };
  const politics = tags.find((tag) => tag.title === 'Politics');
  if (!politics) throw new Error('Seeded Politics tag not found');
  const update = await page.request.put('/api/users/me/tags', {
    data: { preferences: [{ tag_id: politics.id, preference: 'priority' }] },
  });
  if (!update.ok()) {
    throw new Error(`PUT /api/users/me/tags failed: ${update.status()}`);
  }
};

const briefingPanel = (page: Page) =>
  page.getByRole('tabpanel', { name: /^Briefing/ });

test.describe.configure({ mode: 'serial' });

test.describe('briefing', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await prioritisePolitics(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  test('is the landing tab of News', async ({ page }) => {
    await expect(page.getByRole('tab', { name: /^Briefing/ })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    const panel = briefingPanel(page);
    await expect(
      panel.getByRole('heading', { name: 'Here’s what you missed' }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(
      panel.getByRole('region', { name: 'Your topics' }),
    ).toBeVisible();
  });

  test('expanding an item shows why it was picked and its sources', async ({
    page,
  }) => {
    const topics = briefingPanel(page).getByRole('region', {
      name: 'Your topics',
    });
    // Pin the first item itself: a locator filtered on `expanded: false`
    // would jump to the next item once this one opens.
    const item = topics.getByRole('article').first();
    const headline = item.getByRole('button').first();
    await expect(headline).toHaveAttribute('aria-expanded', 'false');
    await headline.click();

    await expect(headline).toHaveAttribute('aria-expanded', 'true');
    await expect(
      item.getByText(/^Matched: Politics \(Priority\)\./),
    ).toBeVisible();
    await item.getByRole('button', { name: /^See all \d+ sources?$/ }).click();
    await expect(item.getByRole('listitem').first()).toBeVisible();
  });

  test('records a story expand and an article open', async ({ page }) => {
    const topics = briefingPanel(page).getByRole('region', {
      name: 'Your topics',
    });
    await expect(topics).toBeVisible({ timeout: 15_000 });
    const item = topics.getByRole('article').first();
    const headline = item.getByRole('button').first();
    await expect(headline).toHaveAttribute('aria-expanded', 'false');

    const isPost = (pattern: RegExp) => (response: Response) =>
      response.request().method() === 'POST' &&
      pattern.test(new URL(response.url()).pathname);

    const expand = page.waitForResponse(
      isPost(/^\/api\/stories\/[^/]+\/expands$/),
    );
    await headline.click();
    const expandResponse = await expand;
    expect(expandResponse.status()).toBe(204);
    expect(expandResponse.request().postDataJSON()).toEqual({
      source: 'briefing',
    });

    // The first link in an expandable item is its first publisher. It opens
    // the publisher in a new tab, which we close straight away.
    const open = page.waitForResponse(isPost(/^\/api\/news\/[^/]+\/opens$/));
    const popup = page.waitForEvent('popup');
    await item.getByRole('link').first().click();
    const openResponse = await open;
    expect(openResponse.status()).toBe(204);
    expect(openResponse.request().postDataJSON()).toEqual({
      source: 'briefing',
    });
    await (await popup).close();
  });

  test('the feed filters leave the briefing alone', async ({ page }) => {
    const panel = briefingPanel(page);
    const topics = panel.getByRole('region', { name: 'Your topics' });

    await expect(topics).toBeVisible({ timeout: 15_000 });
    const unfiltered = await panel.getByRole('article').count();
    expect(unfiltered).toBeGreaterThan(0);

    await page.goto('/news?tag=cricket&hidePaywalled=true');
    await expect(topics).toBeVisible({ timeout: 15_000 });

    await expect(panel.getByRole('radiogroup', { name: /Filter/ })).toHaveCount(
      0,
    );
    await expect(panel.getByRole('article')).toHaveCount(unfiltered);
  });

  test('an item that is part of a bigger story shows its earlier update', async ({
    page,
  }) => {
    // backend/scripts/seed_story_updates.py joins Politics updates 5 and 6
    // and International Affairs update 6 into one story; the Briefing shows
    // Politics update 5 with the two older ones as earlier updates. Its two
    // publishers can make it the Lead, so look across the whole Briefing.
    const panel = briefingPanel(page);
    const marker = panel.getByRole('complementary', {
      name: 'Part of Seeded Politics story',
    });

    await expect(marker).toBeVisible({ timeout: 15_000 });
    await expect(marker.getByRole('listitem')).toHaveCount(2);
    await expect(marker).toContainText('Politics update 6');
    await expect(marker).toContainText('International Affairs update 6');
    const item = panel.getByRole('article').filter({
      has: page.getByRole('complementary', {
        name: 'Part of Seeded Politics story',
      }),
    });
    await expect(
      item.getByRole('button', { name: 'Politics update 5' }),
    ).toBeVisible();
    // One item per story: the earlier update isn't listed on its own.
    await expect(
      panel.getByRole('button', { name: 'Politics update 6' }),
    ).toHaveCount(0);
  });

  test('"Open All news" switches to the feed', async ({ page }) => {
    const panel = briefingPanel(page);
    await panel.getByRole('button', { name: 'Open All news' }).click();

    await expect(page).toHaveURL(/tab=recent/);
    await expect(page.getByRole('tab', { name: 'All news' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
  });

  test('a pending summary fills in without a reload', async ({
    page,
  }, testInfo) => {
    const topics = briefingPanel(page).getByRole('region', {
      name: 'Your topics',
    });
    await expect(topics).toBeVisible({ timeout: 15_000 });

    // Story texts are shared, and the browser projects run at once, so each
    // project fills its own story.
    const index = PROJECTS.indexOf(testInfo.project.name);
    if (index === -1) {
      throw new Error(`Unknown browser project ${testInfo.project.name}`);
    }
    const response = await page.request.get('/api/briefings/current');
    const { items } = (await response.json()) as {
      items: { candidate_id: string; tier: string; position: number }[];
    };
    const story = items
      .filter((item) => item.tier === 'topics')
      .sort((a, b) => a.position - b.position)[index];
    if (!story) {
      throw new Error(`No "Your topics" story #${index + 1} to fill in`);
    }

    const item = topics.getByRole('article').nth(index);
    await item.getByRole('button').first().click();
    const summary = `Live summary for ${testInfo.project.name}, ${Date.now()}.`;
    await expect(item.getByText(summary)).toHaveCount(0);

    const write = await page.request.post('/api/testing/briefings/story-text', {
      headers: { 'X-API-Key': ADMIN_API_KEY },
      data: {
        item_id: story.candidate_id,
        headline: `Live headline for ${testInfo.project.name}`,
        summary,
      },
    });
    expect(write.status()).toBe(204);

    // Arrives over SSE (briefing.updated -> refetch), with no reload.
    await expect(item.getByText(summary)).toBeVisible({ timeout: 20_000 });
    await expect(
      item.getByRole('button', {
        name: `Live headline for ${testInfo.project.name}`,
      }),
    ).toBeVisible();
    await expect(item.getByRole('status')).toHaveCount(0);
  });
});
