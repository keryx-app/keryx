import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Sharing a story (KER-280) from Top stories and from the story page, and the
// share page the link points at (KER-277, KER-279). Uses "Seeded Politics
// story" (backend/scripts/seed_story_updates.py), the one story in Past week.
// Each browser logs in as its own fixture account
// (backend/scripts/seed_user.py), since prioritising Politics writes
// per-user state.
//
// The browsers here have no share sheet in practice, and the share sheet
// can't be driven from a test anyway, so each page drops `navigator.share`
// and the popover is what runs. The stack is served over plain http, where
// browsers give no clipboard, so copying itself is left to the unit tests.
const TEST_PASSWORD = 'super-secret-1';
const STORY_TITLE = 'Seeded Politics story';
// The TLDR the seed gives the story: the share page's description (KER-287).
const STORY_TLDR =
  'Seeded politics and international affairs updates make up this story. Its latest update is Politics update 5.';

const emailFor = (testInfo: TestInfo) =>
  `e2e-story-share-${testInfo.project.name}@keryx.news`;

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

const shareUrlPattern = (storyId: string) =>
  new RegExp(`^https?://[^/]+/s/${storyId}$`);

const expectSharePopover = async (page: Page, storyId: string) => {
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('textbox', { name: 'Link' })).toHaveValue(
    shareUrlPattern(storyId),
  );
  await expect(dialog.getByRole('button', { name: 'Copy link' })).toBeVisible();
};

test.describe.configure({ mode: 'serial' });

test.describe('sharing a story', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await prioritisePolitics(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await page.addInitScript(() => {
      Reflect.deleteProperty(Navigator.prototype, 'share');
    });
    await login(page, emailFor(testInfo));
  });

  test('shares a story from Top stories', async ({ page }) => {
    const storyId = await seededStoryId(page);
    const panel = page.getByRole('tabpanel', { name: 'Top stories' });
    await panel.getByRole('radio', { name: 'Past week' }).click();
    await expect(page).toHaveURL(/period=week/);
    const story = panel.getByRole('article').filter({ hasText: STORY_TITLE });
    await expect(story).toBeVisible({ timeout: 15_000 });

    await story.getByRole('button', { name: 'Share story' }).click();

    await expectSharePopover(page, storyId);
  });

  test('shares a story from its page', async ({ page }) => {
    const storyId = await seededStoryId(page);
    await page.goto(`/stories/${storyId}`);
    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: 'Share story' }).click();

    await expectSharePopover(page, storyId);
  });

  test('serves the preview tags at the share link and redirects to the story', async ({
    page,
  }) => {
    const storyId = await seededStoryId(page);

    const response = await page.request.get(`/s/${storyId}`);
    expect(response.status()).toBe(200);
    const html = await response.text();
    expect(html).toContain(`<meta property="og:title" content="${STORY_TITLE}">`);
    expect(html).toContain(
      `<meta property="og:description" content="${STORY_TLDR} · 3 updates from 2 sources">`,
    );
    expect(html).toContain('property="og:image"');

    await page.goto(`/s/${storyId}`);
    await expect(page).toHaveURL(new RegExp(`/stories/${storyId}$`), {
      timeout: 15_000,
    });
    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });
  });

  test('answers an unknown story with a 404', async ({ page }) => {
    const response = await page.request.get(
      '/s/00000000-0000-0000-0000-000000000000',
    );
    expect(response.status()).toBe(404);
  });
});
