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

const HIDE_PAYWALLED = /Hide paywalled articles/;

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

// The setting is saved on the account, so each test starts from it off.
const resetFeedSettings = async (page: Page) => {
  await page.request.put('/api/users/me/feed-settings', {
    data: { hide_paywalled: false },
  });
};

const openFeedSettings = async (page: Page) => {
  await page.goto('/settings/preferences?tab=feed');
  await expect(
    page.getByRole('heading', { name: 'Feed', level: 2 }),
  ).toBeVisible();
};

const setHidePaywalled = async (page: Page, on: boolean) => {
  await openFeedSettings(page);
  const toggle = page.getByRole('switch', { name: HIDE_PAYWALLED });
  if ((await toggle.isChecked()) !== on) {
    const saved = page.waitForResponse(
      (response) =>
        response.url().includes('/api/users/me/feed-settings') &&
        response.request().method() === 'PUT',
    );
    await toggle.click();
    await saved;
  }
  await expect(toggle).toBeChecked({ checked: on });
};

// Hide paywalled is saved on the account, so tests that flip it can't run
// at the same time as each other.
test.describe.configure({ mode: 'serial' });

test.describe('news paywall', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await muteOtherTopics(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await resetFeedSettings(page);
  });

  test('the News page has no Hide paywalled switch any more', async ({
    page,
  }) => {
    await page.goto('/news?tab=recent');
    await expect(topLevelItems(page)).toHaveCount(7);

    await expect(
      page.getByRole('switch', { name: /Hide paywalled/ }),
    ).toHaveCount(0);
  });

  test('shows a paywall icon on every entry, standalone and inside the group', async ({
    page,
  }) => {
    await page.goto('/news?tab=recent');
    // 6 standalone AI entries + the 1 AI group (2 members, expanded by
    // default) -- see OTHER_TOPICS above. Every one is paywalled.
    await expect(topLevelItems(page)).toHaveCount(7);
    await expect(page.getByRole('img', { name: 'Paywalled' })).toHaveCount(8);
  });

  test('Settings -> Feed shows Hide paywalled articles, off by default', async ({
    page,
  }) => {
    await openFeedSettings(page);

    await expect(
      page.getByRole('switch', { name: HIDE_PAYWALLED }),
    ).not.toBeChecked();
  });

  test('turning Hide paywalled on in Settings clears All news', async ({
    page,
  }) => {
    await setHidePaywalled(page, true);

    await page.goto('/news?tab=recent');

    // Every item on this user's page 1 is paywalled (standalone AI entries
    // and the fully-paywalled AI group alike), so the feed goes empty.
    await expect(page.getByText('No news to show.')).toBeVisible();
    await expect(page).not.toHaveURL(/hidePaywalled=/);
  });

  test('turning Hide paywalled back off restores All news', async ({
    page,
  }) => {
    await setHidePaywalled(page, true);
    await setHidePaywalled(page, false);

    await page.goto('/news?tab=recent');

    await expect(topLevelItems(page)).toHaveCount(7);
    await expect(page.getByText('AI update 1', { exact: true })).toBeVisible();
    await expect(
      page.getByRole('button', { name: new RegExp(GROUP_TITLE) }),
    ).toBeVisible();
  });

  test('the saved setting survives a reload', async ({ page }) => {
    await setHidePaywalled(page, true);

    await page.reload();

    await expect(
      page.getByRole('switch', { name: HIDE_PAYWALLED }),
    ).toBeChecked();
    await page.goto('/news?tab=recent');
    await expect(page.getByText('No news to show.')).toBeVisible();
  });
});
