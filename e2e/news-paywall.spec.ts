import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Isolates this file's tag-preference mutations by logging in as a
// dedicated, pre-seeded fixture account per browser project (see
// backend/scripts/seed_user.py), the same way e2e/news-groups.spec.ts does.
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-paywall-${testInfo.project.name}@keryx.news`;

// Every seeded topic except AI (see backend/scripts/seed_news.py's
// SEED_NEWS_ENTRIES) -- muted so the feed's first page is exactly AI's 7
// items: the 6 standalone entries plus the 1 group seeded by
// backend/scripts/seed_news_groups.py (mirrors news-groups.spec.ts's own
// OTHER_TOPICS). AI is sourced entirely from TechCrunch, the one source
// seeded as paywalled, so every one of those 7 items is paywalled.
const OTHER_TOPICS = [
  'Football',
  'Cricket',
  'Motorsport',
  'Politics',
  'International Affairs',
  'Markets And Finance',
  'Health And Medicine',
  'Media And Culture',
];

const GROUP_TITLE = 'AI and the future of work';

// The page's top-level feed list only -- NewsGroup.tsx renders its own
// nested <ul><li> for the group's members once expanded, and those <li>s
// register as ARIA listitems too, so a page-wide `getByRole('listitem')`
// overcounts by the group's member count (see news-groups.spec.ts, which
// sidesteps this same trap by asserting specific text instead of a
// listitem count). The outer feed list and the nested per-group list
// share the "divide-y divide-border" classes (NewsList.tsx and
// NewsGroup.tsx), so `.first()` isn't enough on its own -- NavigationMenu
// also renders an (unrelated, class-free-of-those-two) <ul> earlier in
// the DOM. Scoping by those shared classes before taking `.first()`
// selects NewsList's <ul> specifically, and its direct `<li>` children
// are exactly the 7 top-level rows, excluding the group's own nested ones.
const topLevelItems = (page: Page) =>
  page.locator('ul.divide-y.divide-border').first().locator('> li');

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See setTopicPreference in news-topics.spec.ts for why this needs a
  // longer-than-default timeout under parallel-worker CPU contention.
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// See news-groups.spec.ts's muteOtherTopics for why this goes straight
// through the API rather than driving the topics preferences page
// repeatedly.
const muteOtherTopics = async (page: Page) => {
  const response = await page.request.get('/api/users/me/tags');
  const { tags } = (await response.json()) as {
    tags: { id: string; title: string }[];
  };
  const preferences = tags
    .filter((tag) => OTHER_TOPICS.includes(tag.title))
    .map((tag) => ({ tag_id: tag.id, preference: 'muted' }));
  await page.request.put('/api/users/me/tags', { data: { preferences } });
};

test.describe('news paywall', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await muteOtherTopics(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await page.goto('/news?tab=recent');
  });

  test('shows a Hide paywalled toggle, unchecked by default, next to Topics', async ({
    page,
  }) => {
    await expect(
      page.getByRole('switch', { name: 'Hide paywalled' }),
    ).toBeVisible();
    await expect(
      page.getByRole('switch', { name: 'Hide paywalled' }),
    ).not.toBeChecked();
  });

  test('shows a paywall icon on every entry, standalone and inside the group', async ({
    page,
  }) => {
    // 6 standalone AI entries + the 1 AI group (2 members, expanded by
    // default) -- see OTHER_TOPICS above. Every one is paywalled.
    await expect(topLevelItems(page)).toHaveCount(7);
    await expect(page.getByRole('img', { name: 'Paywalled' })).toHaveCount(8);
  });

  test('toggling Hide paywalled clears the feed, without a full page reload', async ({
    page,
  }) => {
    await expect(page.getByText('AI update 1', { exact: true })).toBeVisible();
    await expect(
      page.getByRole('button', { name: new RegExp(GROUP_TITLE) }),
    ).toBeVisible();

    await page.getByRole('switch', { name: 'Hide paywalled' }).click();

    // Every item on this user's page 1 is paywalled (standalone AI entries
    // and the fully-paywalled AI group alike), so the feed goes empty.
    await expect(page).toHaveURL(/hidePaywalled=true/);
    await expect(page.getByText('No news to show.')).toBeVisible();
  });

  test('toggling Hide paywalled back off restores the feed', async ({
    page,
  }) => {
    await page.getByRole('switch', { name: 'Hide paywalled' }).click();
    await expect(page.getByText('No news to show.')).toBeVisible();

    await page.getByRole('switch', { name: 'Hide paywalled' }).click();

    await expect(page).not.toHaveURL(/hidePaywalled=/);
    await expect(topLevelItems(page)).toHaveCount(7);
    await expect(page.getByText('AI update 1', { exact: true })).toBeVisible();
  });

  test('the Hide paywalled filter survives a reload', async ({ page }) => {
    await page.getByRole('switch', { name: 'Hide paywalled' }).click();
    await expect(page.getByText('No news to show.')).toBeVisible();

    await page.reload();

    await expect(page).toHaveURL(/hidePaywalled=true/);
    await expect(
      page.getByRole('switch', { name: 'Hide paywalled' }),
    ).toBeChecked();
    await expect(page.getByText('No news to show.')).toBeVisible();
  });
});
