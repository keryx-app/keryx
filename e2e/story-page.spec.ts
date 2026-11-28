import { test, expect, type Page, type TestInfo } from '@playwright/test';

// The story page (KER-230) for "Seeded Politics story", which
// backend/scripts/seed_story_updates.py builds from Politics update 6,
// International Affairs update 6 (both 6 hours old) and Politics update 5
// (5 hours old). Its two publishers make it the one story in Past week, which
// is how the spec finds its id. Each browser logs in as its own fixture
// account (backend/scripts/seed_user.py), since bookmarking writes per-user
// state.
const TEST_PASSWORD = 'super-secret-1';
const STORY_TITLE = 'Seeded Politics story';

const emailFor = (testInfo: TestInfo) =>
  `e2e-story-page-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
  // Let News finish loading first: Firefox aborts a goto that starts while
  // the post-login page is still navigating.
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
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

test.describe('story page', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  test('shows the story and its updates oldest first', async ({ page }) => {
    await page.goto(`/stories/${await seededStoryId(page)}`);

    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(
      page.getByText(/^3 updates · 2 sources · Last update /),
    ).toBeVisible();

    const timeline = page.getByRole('list', { name: 'Updates, oldest first' });
    const headlines = timeline.getByRole('heading', { level: 2 });
    await expect(headlines).toHaveCount(3);
    // The two 6-hour-old updates come first, in either order, then the
    // newest, marked Latest.
    const firstTwo = await headlines.evaluateAll((nodes) =>
      nodes.slice(0, 2).map((node) => node.textContent),
    );
    expect(firstTwo.sort()).toEqual([
      'International Affairs update 6',
      'Politics update 6',
    ]);
    await expect(headlines.last()).toHaveText('Politics update 5');
    await expect(timeline.getByText('Latest', { exact: true })).toBeVisible();

    await expect(
      page.getByRole('link', { name: 'Jump to the latest update' }),
    ).toHaveAttribute('href', /^#update-/);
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

  test('says when a story is not available', async ({ page }) => {
    await page.goto('/stories/00000000-0000-0000-0000-000000000000');

    await expect(
      page.getByRole('heading', { name: "This story isn't available" }),
    ).toBeVisible({ timeout: 15_000 });
  });
});
