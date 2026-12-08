import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Top stories marks stories New or Updated against the reader's previous
// visit to News, which every News page load stamps. This file logs in as a
// dedicated fixture account per browser project (backend/scripts/seed_user.py)
// so the projects don't stamp each other's visits.
//
// The stories come from seed_news.py. A Priority on AI puts the AI stories at
// the top of Past 24h: standalone entries 1 to 6 hours old, and the seeded
// group "AI and the future of work" (seed_news_groups.py) with articles 7 and
// 8 hours old. seed_story_updates.py also joins three updates 5 and 6 hours
// old, from two publishers, into "Seeded Politics story". Setting the
// previous visit between that story's updates makes it Updated (a new update
// started since) and the newer AI stories New. Two publishers is also what
// puts it, alone, in Past week.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;
const PROJECTS = ['chromium', 'firefox', 'webkit'];
const STORY_TLDR =
  'Seeded politics and international affairs updates make up this story. Its latest update is Politics update 5.';

type TopStoryItem = {
  candidate_id: string;
  story_id: string;
  rank: number;
  update_count: number;
  period_updates: { id: string; date: string }[];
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

/** Places the reader's previous visit halfway between the first and last
 * update of the first Past 24h story with more than one update. */
const setPreviousVisitInsideAStory = async (page: Page, email: string) => {
  const response = await page.request.get('/api/top-stories?period=day');
  if (!response.ok()) {
    throw new Error(`GET /api/top-stories failed: ${response.status()}`);
  }
  const { items } = (await response.json()) as { items: TopStoryItem[] };
  const story = items.find((item) => {
    const dates = item.period_updates.map((update) => update.date);
    return new Set(dates).size > 1;
  });
  if (!story) throw new Error('No seeded story has updates on two dates');

  const dates = story.period_updates.map((update) => Date.parse(update.date));
  const first = Math.min(...dates);
  const last = Math.max(...dates);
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

// Top stories is News' default tab, so it is open without a `?tab=`.
const openTopStories = async (page: Page) => {
  await expect(page).not.toHaveURL(/tab=/);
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
    // Three periods, two reloads and the Week timeline: more than the
    // default 30 s on a loaded Firefox or WebKit run.
    test.slow();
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
    // Only the seeded multi-update story has the 2+ publishers the week
    // needs. It's titled by the story and lists its updates, newest first.
    const story = panel.getByRole('article').filter({
      hasText: 'Seeded Politics story',
    });
    await expect(story).toBeVisible({ timeout: 15_000 });
    await expect(panel.getByRole('article')).toHaveCount(1);
    // The title row counts every update of the story.
    await expect(story.getByRole('button').first()).toContainText('3 updates');
    const updates = story.getByRole('list', { name: 'Updates in this period' });
    await expect(updates.getByRole('listitem')).toHaveCount(3);
    await expect(updates.getByRole('listitem').first()).toContainText(
      'Politics update 5',
    );
    await expect(updates.getByRole('listitem').first()).toContainText(
      'New since your visit',
    );
    await expect(story.getByText('Updated', { exact: true })).toBeVisible();

    await panel.getByRole('radio', { name: 'Past 24h' }).click();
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

  test('lists Past 24h by rank, with no day headers', async ({ page }) => {
    await openTopStories(page);
    const panel = topStoriesPanel(page);

    // Day headers are regions; an open story's TLDR is one too, so it's
    // left out of the count.
    await expect(
      panel.getByRole('region', { name: /^(?!TLDR$)/ }),
    ).toHaveCount(0);
    const ranks = await panel
      .getByRole('article')
      .evaluateAll((stories) =>
        stories.map((story) =>
          Number(story.querySelector('button span')?.textContent?.slice(1)),
        ),
      );
    expect(ranks.length).toBeGreaterThan(1);
    expect(ranks).toEqual(ranks.map((_, index) => index + 1));

    // Longer periods still group by day.
    await panel.getByRole('radio', { name: 'Past week' }).click();
    await expect(panel.getByRole('region').first()).toBeVisible({
      timeout: 15_000,
    });
  });

  test('shows the TLDR of a story with several updates', async ({ page }) => {
    await openTopStories(page);
    const panel = topStoriesPanel(page);
    await panel.getByRole('radio', { name: 'Past week' }).click();

    // The seeded multi-update story is the week's only story, open as #1,
    // with the TLDR backend/scripts/seed_story_updates.py gives it.
    const story = panel.getByRole('article').filter({
      hasText: 'Seeded Politics story',
    });
    const tldr = story.getByRole('region', { name: 'TLDR' });
    await expect(tldr).toBeVisible({ timeout: 15_000 });
    await expect(tldr).toContainText(STORY_TLDR);

    // Collapsed, the card keeps the start of the TLDR, without the box.
    await story.getByRole('button').first().click();
    await expect(tldr).toHaveCount(0);
    await expect(story.getByText(STORY_TLDR)).toBeVisible();
  });

  test('collapses a story to its title and chips, and opens its story page', async ({
    page,
  }) => {
    await openTopStories(page);

    // A single-update story below rank #1, so it starts collapsed.
    const story = topStoriesPanel(page)
      .getByRole('article')
      .filter({ hasNotText: /\d+ updates/ })
      .last();
    const title = story.getByRole('button').first();
    await expect(title).toHaveAttribute('aria-expanded', 'false');
    await expect(story.getByRole('link')).toHaveCount(0);

    await title.click();
    await expect(title).toHaveAttribute('aria-expanded', 'true');
    await story.getByRole('link', { name: 'View story', exact: true }).click();

    await expect(page).toHaveURL(/\/stories\/[^/#]+$/);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('the Personalized switch ranks by coverage alone, and the URL keeps it', async ({
    page,
  }) => {
    await openTopStories(page);
    const panel = topStoriesPanel(page);
    const toggle = panel.getByRole('switch', { name: 'Personalized' });

    // Personalized: the AI Priority puts an AI story at #1, which starts open
    // and says why it matched.
    await expect(toggle).toBeChecked();
    await expect(panel.getByText(/ranked by your interests/)).toBeVisible();
    await expect(panel.getByText(/AI \(Priority\)/)).toBeVisible();

    await toggle.click();

    await expect(page).toHaveURL(/personalized=false/);
    await expect(toggle).not.toBeChecked();
    await expect(
      panel.getByText(/ranked by how widely they were covered\.$/),
    ).toBeVisible({ timeout: 15_000 });
    await expect(panel.getByText(/\(Priority\)/)).toHaveCount(0);

    await page.reload();
    await expect(
      topStoriesPanel(page).getByRole('switch', { name: 'Personalized' }),
    ).not.toBeChecked({ timeout: 15_000 });
  });

  test('shows a story summary as soon as it is written, with no reload', async ({
    page,
  }, testInfo) => {
    await openTopStories(page);
    const panel = topStoriesPanel(page);

    // Story texts are shared, and the browser projects run at once, so each
    // project fills its own story, counted from the bottom of Past 24h.
    const index = PROJECTS.indexOf(testInfo.project.name);
    if (index === -1) {
      throw new Error(`Unknown browser project ${testInfo.project.name}`);
    }
    const response = await page.request.get('/api/top-stories?period=day');
    const { items } = (await response.json()) as { items: TopStoryItem[] };
    const ranked = [...items].sort((a, b) => a.rank - b.rank);
    const position = ranked.length - 1 - index;
    const target = ranked[position];
    if (!target || position === 0) {
      throw new Error(`Not enough Past 24h stories for ${testInfo.project.name}`);
    }

    const story = panel.getByRole('article').nth(position);
    await story.getByRole('button').first().click();
    const summary = `Live summary for ${testInfo.project.name}, ${Date.now()}.`;
    await expect(story.getByText(summary)).toHaveCount(0);

    // A story with several updates shows only its newest period update's
    // summary, so that's the text to write; a one-update story shows its
    // own (the candidate's).
    const shownUpdateId =
      target.update_count > 1
        ? target.period_updates[target.period_updates.length - 1].id
        : target.candidate_id;
    const write = await page.request.post('/api/testing/story-text', {
      headers: { 'X-API-Key': ADMIN_API_KEY },
      data: {
        item_id: shownUpdateId,
        headline: `Live headline for ${testInfo.project.name}`,
        summary,
      },
    });
    expect(write.status()).toBe(204);

    // Arrives over SSE (top_stories.updated -> refetch), with no reload.
    await expect(story.getByText(summary)).toBeVisible({ timeout: 20_000 });
  });

  test('bookmarks a story from the list', async ({ page }) => {
    await openTopStories(page);
    const response = await page.request.get('/api/top-stories?period=day');
    const { items } = (await response.json()) as { items: TopStoryItem[] };
    const first = items.find((item) => item.rank === 1);
    if (!first) throw new Error('Past 24h has no stories');
    const savedIds = async () => {
      const list = await page.request.get('/api/stories/bookmarks');
      const { items: saved } = (await list.json()) as {
        items: { id: string }[];
      };
      return saved.map((item) => item.id);
    };

    const story = topStoriesPanel(page).getByRole('article').first();
    const save = story.getByRole('button', { name: 'Bookmark story' });
    await expect(save).toHaveAttribute('aria-pressed', 'false');
    await save.click();
    const unsave = story.getByRole('button', { name: 'Remove story bookmark' });
    await expect(unsave).toHaveAttribute('aria-pressed', 'true');
    // Saving doesn't expand or collapse the story.
    await expect(story.getByRole('button').first()).toHaveAttribute(
      'aria-expanded',
      'true',
    );
    await expect.poll(savedIds).toContain(first.story_id);

    // Survives a reload: it was saved, not just drawn.
    await page.reload();
    await expect(unsave).toHaveAttribute('aria-pressed', 'true', {
      timeout: 15_000,
    });

    // Unsaving leaves the account as it was for the next run.
    await unsave.click();
    await expect(save).toHaveAttribute('aria-pressed', 'false');
    await expect.poll(savedIds).not.toContain(first.story_id);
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
