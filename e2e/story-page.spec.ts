import { test, expect, type Page, type TestInfo } from '@playwright/test';

// The story page (KER-230) for "Seeded Politics story", which
// backend/scripts/seed_story_updates.py builds from Politics update 6,
// International Affairs update 6 (both 6 hours old) and Politics update 5
// (5 hours old), with the TLDR the seed gives it. Its two publishers make it the one story in Past week, which
// is how the spec finds its id. Each browser logs in as its own fixture
// account (backend/scripts/seed_user.py), since bookmarking writes per-user
// state.
const TEST_PASSWORD = 'super-secret-1';
const STORY_TITLE = 'Seeded Politics story';
const STORY_TLDR =
  'Seeded politics and international affairs updates make up this story. Its latest update is Politics update 5.';

const emailFor = (testInfo: TestInfo) =>
  `e2e-story-page-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // The first login after the stack starts can take longer than the usual
  // 15 s.
  await expect(page).toHaveURL(/\/news$/, { timeout: 30_000 });
  // Let News finish loading first: Firefox aborts a goto that starts while
  // the post-login page is still navigating.
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Priority on Politics ranks the seeded story near the top of Top stories.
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

const seededStoryId = async (page: Page): Promise<string> => {
  const response = await page.request.get('/api/top-stories?period=week');
  if (!response.ok()) {
    throw new Error(`GET /api/top-stories failed: ${response.status()}`);
  }
  const { items } = (await response.json()) as {
    items: { story_id: string; title: string }[];
  };
  const story = items.find((item) => item.title === STORY_TITLE);
  if (!story) throw new Error(`"${STORY_TITLE}" is not in Past week`);
  return story.story_id;
};

test.describe.configure({ mode: 'serial' });

test.describe('story page', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await prioritisePolitics(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  test('shows the story and its updates newest first', async ({ page }) => {
    await page.goto(`/stories/${await seededStoryId(page)}`);

    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(
      page.getByText(/^3 updates · 2 sources · Last update /),
    ).toBeVisible();

    const timeline = page.getByRole('list', { name: 'Updates, newest first' });
    const headlines = timeline.getByRole('heading', { level: 2 });
    await expect(headlines).toHaveCount(3);
    // The newest update first, marked Latest, then the two 6-hour-old
    // updates in either order.
    await expect(headlines.first()).toHaveText('Politics update 5');
    await expect(timeline.getByText('Latest', { exact: true })).toBeVisible();
    const lastTwo = await headlines.evaluateAll((nodes) =>
      nodes.slice(1).map((node) => node.textContent),
    );
    expect(lastTwo.sort()).toEqual([
      'International Affairs update 6',
      'Politics update 6',
    ]);
  });

  test('shows the TLDR above the updates', async ({ page }) => {
    await page.goto(`/stories/${await seededStoryId(page)}`);

    const tldr = page.getByRole('region', { name: 'TLDR' });
    await expect(tldr).toBeVisible({ timeout: 15_000 });
    await expect(tldr).toContainText(STORY_TLDR);
  });

  test('gives the title the full width on a phone', async ({ page }) => {
    // KER-313: the header actions used to sit beside the title, squeezing it
    // into a narrow column and running off the right of the screen.
    const viewport = { width: 390, height: 844 };
    await page.setViewportSize(viewport);
    await page.goto(`/stories/${await seededStoryId(page)}`);

    const title = page.getByRole('heading', { level: 1, name: STORY_TITLE });
    await expect(title).toBeVisible({ timeout: 15_000 });
    const titleBox = await title.boundingBox();
    expect(titleBox!.width).toBeGreaterThan(viewport.width * 0.8);

    const saveBox = await page
      .getByRole('button', { name: /^(Bookmark story|Remove story bookmark)$/ })
      .boundingBox();
    expect(saveBox!.y).toBeGreaterThanOrEqual(titleBox!.y + titleBox!.height);
    expect(saveBox!.x + saveBox!.width).toBeLessThanOrEqual(viewport.width);
  });

  test('bookmarks an article and goes back to News', async ({ page }) => {
    await page.goto(`/stories/${await seededStoryId(page)}`);

    const bookmark = page.getByRole('button', {
      name: /^(Bookmark|Remove bookmark): Politics update 5$/,
    });
    await expect(bookmark).toBeVisible({ timeout: 15_000 });
    const wasPressed = (await bookmark.getAttribute('aria-pressed')) === 'true';
    await bookmark.click();
    await expect(bookmark).toHaveAttribute(
      'aria-pressed',
      wasPressed ? 'false' : 'true',
    );
    // Survives a reload: it was saved, not just drawn.
    await page.reload();
    await expect(bookmark).toHaveAttribute(
      'aria-pressed',
      wasPressed ? 'false' : 'true',
      { timeout: 15_000 },
    );

    await page.getByRole('link', { name: 'Back to News' }).click();
    await expect(page).toHaveURL(/\/news/);
  });

  test('bookmarks the story from its header', async ({ page }) => {
    const storyId = await seededStoryId(page);
    const saved = async () => {
      const response = await page.request.get('/api/stories/bookmarks');
      expect(response.ok()).toBe(true);
      const { items } = (await response.json()) as {
        items: { id: string; has_new_update: boolean }[];
      };
      return items.find((item) => item.id === storyId);
    };
    await page.goto(`/stories/${storyId}`);

    const save = page.getByRole('button', { name: 'Bookmark story' });
    await expect(save).toHaveAttribute('aria-pressed', 'false', {
      timeout: 15_000,
    });
    await save.click();
    const unsave = page.getByRole('button', { name: 'Remove story bookmark' });
    await expect(unsave).toHaveAttribute('aria-pressed', 'true');
    await expect.poll(saved).toMatchObject({ has_new_update: false });

    // Survives a reload: it was saved, not just drawn.
    await page.reload();
    await expect(unsave).toHaveAttribute('aria-pressed', 'true', {
      timeout: 15_000,
    });

    // Unsaving leaves the account as it was for the next run.
    await unsave.click();
    await expect(save).toHaveAttribute('aria-pressed', 'false');
    await expect.poll(saved).toBeUndefined();
  });

  test('says when a story is not available', async ({ page }) => {
    await page.goto('/stories/00000000-0000-0000-0000-000000000000');

    await expect(
      page.getByRole('heading', { name: "This story isn't available" }),
    ).toBeVisible({ timeout: 15_000 });
  });

  test('a Top stories update opens the story page at that update', async ({
    page,
  }) => {
    await page.goto('/news?period=week');
    const story = page
      .getByRole('tabpanel', { name: 'Top stories' })
      .getByRole('article')
      .filter({ hasText: STORY_TITLE });
    await expect(story).toBeVisible({ timeout: 15_000 });

    await story
      .getByRole('list', { name: 'Updates in this period' })
      .getByRole('link', { name: 'Politics update 5' })
      .click();

    await expect(page).toHaveURL(/\/stories\/[^/#]+#update-.+$/);
    await expect(
      page.getByRole('heading', { level: 2, name: 'Politics update 5' }),
    ).toBeInViewport({ timeout: 15_000 });
  });

  test('All news marks the story and opens its page', async ({ page }) => {
    await page.goto('/news?tab=recent');
    const marker = page
      .getByRole('complementary', { name: `Part of ${STORY_TITLE}` })
      .first();
    await expect(marker).toBeVisible({ timeout: 15_000 });

    await marker
      .getByRole('link', { name: `View story: ${STORY_TITLE}` })
      .click();

    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });
  });

  test('keeps the story live over its event stream', async ({ page }) => {
    // Summaries written after the page loads arrive over SSE (KER-233), so
    // the stream must get through Traefik as an unbuffered event stream.
    const stream = page.waitForResponse((response) =>
      /\/api\/stories\/[^/]+\/subscribe$/.test(response.url()),
    );
    await page.goto(`/stories/${await seededStoryId(page)}`);

    const response = await stream;
    expect(response.status()).toBe(200);
    expect(response.headers()['content-type']).toContain('text/event-stream');
  });
});
