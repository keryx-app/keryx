import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Top stories marks stories New or Updated against the reader's previous
// visit to News, which every News page load stamps. This file logs in as a
// dedicated fixture account per browser project (backend/scripts/seed_user.py)
// so the projects don't stamp each other's visits.
//
// The stories come from seed_news.py. A Priority on AI puts the AI stories at
// the top of Past day: standalone entries 1 to 6 hours old, and the seeded
// group "AI and the future of work" (seed_news_groups.py) with articles 7 and
// 8 hours old. Setting the previous visit between that group's two articles
// makes the group Updated and the newer AI stories New.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;

type TopStoryItem = {
  candidate_id: string;
  first_seen_at: string;
  last_updated_at: string;
};

const emailFor = (testInfo: TestInfo) =>
  `e2e-top-stories-${testInfo.project.name}@keryx.news`;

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

const prioritiseAi = async (page: Page) => {
  const response = await page.request.get('/api/users/me/tags');
  if (!response.ok()) {
    throw new Error(`GET /api/users/me/tags failed: ${response.status()}`);
  }
  const { tags } = (await response.json()) as {
    tags: { id: string; title: string }[];
  };
  const ai = tags.find((tag) => tag.title === 'AI');
  if (!ai) throw new Error('Seeded AI tag not found');
  const update = await page.request.put('/api/users/me/tags', {
    data: { preferences: [{ tag_id: ai.id, preference: 'priority' }] },
  });
  if (!update.ok()) {
    throw new Error(`PUT /api/users/me/tags failed: ${update.status()}`);
  }
};

/** Places the reader's previous visit halfway through the first Past day
 * story that has articles on both sides of it. */
const setPreviousVisitInsideAStory = async (page: Page, email: string) => {
  const response = await page.request.get('/api/top-stories?period=day');
  if (!response.ok()) {
    throw new Error(`GET /api/top-stories failed: ${response.status()}`);
  }
  const { items } = (await response.json()) as { items: TopStoryItem[] };
  const story = items.find(
    (item) => item.first_seen_at !== item.last_updated_at,
  );
  if (!story) throw new Error('No seeded story spans more than one article');

  const first = Date.parse(story.first_seen_at);
  const last = Date.parse(story.last_updated_at);
  const lastSeenAt = new Date((first + last) / 2).toISOString();

  const write = await page.request.post('/api/testing/users/last-seen', {
    headers: { 'X-API-Key': ADMIN_API_KEY },
    data: { email, last_seen_at: lastSeenAt },
  });
  if (!write.ok()) {
    throw new Error(`POST /api/testing/users/last-seen: ${write.status()}`);
  }
};

const topStoriesPanel = (page: Page) =>
  page.getByRole('tabpanel', { name: 'Top stories' });

const openTopStories = async (page: Page) => {
  await page.getByRole('tab', { name: 'Top stories' }).click();
  await expect(page).toHaveURL(/tab=top/);
  await expect(
    topStoriesPanel(page).getByRole('article').first(),
  ).toBeVisible({ timeout: 15_000 });
};

test.describe.configure({ mode: 'serial' });

test.describe('top stories', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await prioritiseAi(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  test('marks New and Updated stories, keeps them across periods, and clears them on reload', async ({
    page,
  }, testInfo) => {
    await setPreviousVisitInsideAStory(page, emailFor(testInfo));
    // A fresh page load reads the visit we just set, and stamps a new one.
    await page.reload();
    await openTopStories(page);

    const panel = topStoriesPanel(page);
    await expect(panel.getByText('New', { exact: true }).first()).toBeVisible();
    await expect(
      panel.getByText('Updated', { exact: true }).first(),
    ).toBeVisible();
    await expect(panel.getByRole('status')).toHaveText(/\d+ new · \d+ updated since /);
    // Rank #1 is open on load.
    await expect(
      panel.getByRole('article').first().getByRole('button').first(),
    ).toHaveAttribute('aria-expanded', 'true');

    await panel.getByRole('radio', { name: 'Past week' }).click();
    await expect(page).toHaveURL(/period=week/);
    await expect(
      panel.getByRole('radio', { name: 'Past week' }),
    ).toBeChecked();
    // Seeded stories each have one publisher, so the week (2+ publishers)
    // is empty.
    await expect(panel.getByText('Nothing in this period yet.')).toBeVisible({
      timeout: 15_000,
    });

    await panel.getByRole('radio', { name: 'Past day' }).click();
    await expect(page).not.toHaveURL(/period=/);
    await expect(
      panel.getByText('Updated', { exact: true }).first(),
    ).toBeVisible({ timeout: 15_000 });

    // The reload's previous visit is the load above, after every seeded
    // article, so nothing is new or updated any more.
    await page.reload();
    await expect(panel.getByRole('article').first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(panel.getByRole('status')).toHaveText(/^Nothing new since /);
    await expect(panel.getByText('New', { exact: true })).toHaveCount(0);
    await expect(panel.getByText('Updated', { exact: true })).toHaveCount(0);
  });

  test('fits a 375 px screen without horizontal scroll', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await openTopStories(page);

    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
});
