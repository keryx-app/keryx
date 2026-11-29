import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Bookmarked › Stories (KER-247) for "Seeded Politics story", which
// backend/scripts/seed_story_updates.py builds from three updates 5 and 6
// hours old. Its two publishers make it the one story in Past week, which is
// how the spec finds its id. Each browser logs in as its own fixture account
// (backend/scripts/seed_user.py), since saving writes per-user state.
const TEST_PASSWORD = 'super-secret-1';
const ADMIN_API_KEY = process.env.ADMIN_API_KEY as string;
const STORY_TITLE = 'Seeded Politics story';
const HOUR = 60 * 60 * 1000;

const emailFor = (testInfo: TestInfo) =>
  `e2e-story-bookmarks-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/, { timeout: 30_000 });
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

const savedStories = (page: Page) =>
  page.getByRole('tabpanel', { name: /^Stories/ });

const openSavedStories = async (page: Page) => {
  await page.goto('/news?tab=bookmarked&saved=stories');
  await expect(
    page.getByRole('tab', { name: /^Stories/, selected: true }),
  ).toBeVisible({ timeout: 15_000 });
};

test.describe.configure({ mode: 'serial' });

test.describe('saved stories', () => {
  let storyId: string;

  // An account's first sign-in, and its first Top stories request, rank its
  // stories for every period, which can take longer than a test's 30 s when
  // the browsers sign in at once. Do that once here, with room to spare, as
  // story-page.spec.ts does.
  test.beforeAll(async ({ browser }, testInfo) => {
    testInfo.setTimeout(90_000);
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    storyId = await seededStoryId(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  // Leaves the account with nothing saved for the next test or run.
  test.afterEach(async ({ page }) => {
    await page.request.delete(`/api/stories/${storyId}/bookmarks`);
  });

  test('lists a saved story under Bookmarked › Stories and unsaves it', async ({
    page,
  }) => {
    const save = await page.request.post(`/api/stories/${storyId}/bookmarks`);
    expect(save.status()).toBe(201);

    await openSavedStories(page);
    await expect(page.getByRole('tab', { name: 'Bookmarked 1' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Stories 1' })).toBeVisible();
    const panel = savedStories(page);
    await expect(panel.getByRole('link', { name: STORY_TITLE })).toBeVisible();
    await expect(panel.getByText(/^3 updates · Last update /)).toBeVisible();

    await panel
      .getByRole('button', { name: `Remove story bookmark: ${STORY_TITLE}` })
      .click();

    await expect(panel.getByText('No saved stories yet.')).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Bookmarked' })).toBeVisible();
  });

  test('marks a story Updated until the reader opens it', async ({
    page,
  }, testInfo) => {
    const save = await page.request.post(`/api/stories/${storyId}/bookmarks`);
    expect(save.status()).toBe(201);
    // Last opened between the story's 6- and 5-hour-old updates, so the
    // newer one is new since.
    const seen = await page.request.post('/api/testing/story-bookmarks/seen', {
      headers: { 'X-API-Key': ADMIN_API_KEY },
      data: {
        email: emailFor(testInfo),
        story_id: storyId,
        seen_at: new Date(Date.now() - 5.5 * HOUR).toISOString(),
      },
    });
    expect(seen.status()).toBe(204);

    await openSavedStories(page);
    const panel = savedStories(page);
    await expect(panel.getByText('Updated', { exact: true })).toBeVisible();

    // Opening the story stamps it seen; wait for that before leaving, so the
    // navigation can't cancel it.
    const stamped = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/api/stories/${storyId}/bookmarks/seen`) &&
        response.request().method() === 'POST',
    );
    await panel.getByRole('link', { name: STORY_TITLE }).click();
    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });
    expect((await stamped).status()).toBe(204);

    await openSavedStories(page);
    await expect(panel.getByRole('link', { name: STORY_TITLE })).toBeVisible();
    await expect(panel.getByText('Updated', { exact: true })).toHaveCount(0);
  });
});
