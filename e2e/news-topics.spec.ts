import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Every test below mutates persistent per-user state (the rows in
// selected_tags), unlike the rest of the e2e suite. Playwright runs each
// browser as its own "project" in parallel against the same backend (see
// `just e2e`, which runs chromium/firefox/webkit together), so if these tests
// shared the seeded admin fixture the way the read-only specs do, concurrent
// projects would race each other's preference changes. Logging in as a
// dedicated, pre-seeded fixture account per browser project (see
// backend/scripts/seed_user.py) instead gives each project its own isolated
// preferences -- test.describe.configure({ mode: 'serial' }) still keeps
// this file's tests ordered *within* a project, which the tests below rely
// on (each assumes the previous test restored every topic to 'Normal').
const TEST_PASSWORD = 'super-secret-1';

type Preference = 'Muted' | 'Normal' | 'Priority';

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-topics-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // The homepage redirects a signed-in visitor on to their feed. Wait for the
  // feed itself to render, not just the URL: the URL flips as soon as the
  // client-side redirect chain (/auth/login -> / -> /news) updates history,
  // but RequireAuth is still resolving the session at that point. Returning
  // mid-transition lets a following page.goto() race the settling navigation,
  // which Firefox/WebKit abort (NS_BINDING_ABORTED / "Frame load interrupted").
  await expect(page).toHaveURL(/\/news$/);
  // Same longer-than-default timeout as setTopicPreference below -- under
  // parallel-worker CPU contention the default 5s expect timeout can miss
  // this too.
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Navigates to the preferences page, sets one topic's preference, saves,
// and navigates back to /news. Every test that moves a topic off 'Normal'
// is responsible for calling this again to set it back, so this serial
// file leaves the user at the all-'Normal' default for the next test.
const setTopicPreference = async (
  page: Page,
  topic: string,
  preference: Preference,
) => {
  // Reach the page through the in-app "Topics" link rather than
  // page.goto(): a hard navigation issued while /news is still settling
  // its own client-side navigation is the same mid-transition race login()
  // above warns about, and WebKit aborts it ("interrupted by another
  // navigation to /news").
  if (!page.url().includes('/settings/preferences')) {
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
  }
  const group = page.getByRole('radiogroup', { name: topic, exact: true });
  // Same longer-than-default timeout as setTopicPreference's "Saving…"
  // check below -- under parallel-worker CPU contention the default 5s
  // expect timeout can miss the Preferences page still rendering its
  // "Loading topics…" state.
  await expect(group).toBeVisible({ timeout: 15_000 });
  await group.getByRole('radio', { name: `${topic}: ${preference}` }).click();
  await page.getByRole('button', { name: 'Save' }).click();
  // See news-groups.spec.ts's muteOtherTopics for why this needs a longer-
  // than-default timeout: the button only re-enables once the save's PUT
  // round trip resolves, which the default 5s expect timeout can miss
  // under load.
  await expect(
    page.getByRole('button', { name: 'Saving…' }),
  ).not.toBeVisible({ timeout: 15_000 });
  await page.goto('/news?tab=recent');
  // Let /news finish settling before the caller navigates again (see the
  // comment at the top of this function).
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Every mutating test below restores its topic to 'Normal' before it ends,
// but a run that fails partway through wouldn't get that far -- and unlike
// a freshly-registered-per-run account, this fixture account persists
// across every `just e2e`/single-test invocation until the next full
// `just e2e-db-reset`. PUT replaces every stored preference row wholesale
// (api/crud/users.py's replace_user_tag_preferences), so an empty list
// wipes any leftover Muted/Priority state back to the all-'Normal' default
// regardless of how the previous run ended.
const resetTagPreferences = async (page: Page) => {
  await page.request.put('/api/users/me/tags', { data: { preferences: [] } });
};

test.describe.configure({ mode: 'serial' });

test.describe('news topics', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await resetTagPreferences(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await page.goto('/news?tab=recent');
  });

  test('shows a Topics link above the news table', async ({ page }) => {
    await expect(
      page.getByRole('button', { name: 'Topics', exact: true }),
    ).toBeVisible();
  });

  test('lists topics grouped by category, each defaulting to Normal', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics', exact: true }).click();

    // See setTopicPreference below for why this needs a longer-than-default
    // timeout under parallel-worker CPU contention.
    await expect(
      page.getByRole('heading', { name: 'Preferences' }),
    ).toBeVisible({ timeout: 15_000 });

    // Seeded categories, see backend/scripts/data/tags.json.
    await expect(page.getByRole('heading', { name: 'Sports' })).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Technology' }),
    ).toBeVisible();

    const football = page.getByRole('radiogroup', {
      name: 'Football',
      exact: true,
    });
    await expect(football).toBeVisible();
    await expect(
      football.getByRole('radio', { name: 'Football: Normal' }),
    ).toBeChecked();
    await expect(
      football.getByRole('radio', { name: 'Football: Muted' }),
    ).not.toBeChecked();
  });

  test('by default (nothing muted) the feed shows news from every topic', async ({
    page,
  }) => {
    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);

    // The newest entry of every seeded topic is ~1h old (see
    // backend/scripts/seed_news.py), so all of them sit on page 1.
    await expect(page.getByText('Football update 1')).toBeVisible();
    await expect(page.getByText('Cricket update 1')).toBeVisible();
    await expect(page.getByText('AI update 1')).toBeVisible();
  });

  test('shows topic pills above the news list', async ({ page }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await expect(pills).toBeVisible();
    await expect(
      pills.getByRole('radio', { name: 'All', exact: true }),
    ).toBeChecked();
    await expect(pills.getByRole('radio', { name: 'Football' })).toBeVisible();
    await expect(pills.getByRole('radio', { name: 'Cricket' })).toBeVisible();
    await expect(
      pills.getByRole('radio', { name: 'AI', exact: true }),
    ).toBeVisible();
  });

  test('selecting a topic pill filters the feed to that topic', async ({
    page,
  }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await pills.getByRole('radio', { name: 'Football' }).click();

    await expect(page).toHaveURL(/tag=football/);
    await expect(
      page.getByText('Football update 1', { exact: true }),
    ).toBeVisible();
    await expect(page.getByText('Cricket update 1')).not.toBeVisible();
    await expect(page.getByText('AI update 1')).not.toBeVisible();
  });

  test('the selected topic pill survives a reload', async ({ page }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await pills.getByRole('radio', { name: 'Cricket' }).click();
    await expect(
      page.getByText('Cricket update 1', { exact: true }),
    ).toBeVisible();

    await page.reload();

    await expect(page).toHaveURL(/tag=cricket/);
    await expect(
      page
        .getByRole('radiogroup', { name: 'Filter news by topic' })
        .getByRole('radio', { name: 'Cricket' }),
    ).toBeChecked();
    await expect(
      page.getByText('Cricket update 1', { exact: true }),
    ).toBeVisible();
    await expect(page.getByText('Football update 1')).not.toBeVisible();
  });

  test('clicking "All" clears the topic filter', async ({ page }) => {
    const pills = page.getByRole('radiogroup', {
      name: 'Filter news by topic',
    });
    await pills.getByRole('radio', { name: 'Football' }).click();
    await expect(page.getByText('Cricket update 1')).not.toBeVisible();

    await pills.getByRole('radio', { name: 'All', exact: true }).click();

    await expect(page).not.toHaveURL(/tag=/);
    await expect(page.getByText('Football update 1')).toBeVisible();
    await expect(page.getByText('Cricket update 1')).toBeVisible();
    await expect(page.getByText('AI update 1')).toBeVisible();
  });

  test('a preference change is not applied until Save is clicked', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    const football = page.getByRole('radiogroup', {
      name: 'Football',
      exact: true,
    });
    await football.getByRole('radio', { name: 'Football: Muted' }).click();
    await expect(
      football.getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked();

    // Navigating away without saving discards the unsaved change -- there's
    // no dialog to dismiss any more, the page itself is the "draft".
    await page.goto('/news');
    await page.getByRole('button', { name: 'Topics', exact: true }).click();

    await expect(
      page
        .getByRole('radiogroup', { name: 'Football', exact: true })
        .getByRole('radio', { name: 'Football: Normal' }),
    ).toBeChecked();
  });

  test('muting a topic hides its entries and the choice survives a reload', async ({
    page,
  }) => {
    // Each Save rebuilds the reader's briefing in the request, which takes a
    // few seconds now that the e2e seed computes story candidates (KER-180).
    // Two saves, a login and several /news loads don't fit in the default 30s.
    test.slow();
    await setTopicPreference(page, 'Football', 'Muted');

    // See setTopicPreference above for why these need a longer-than-default
    // timeout under parallel-worker CPU contention.
    await expect(page.getByText('Football update 1')).not.toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText('Cricket update 1')).toBeVisible({
      timeout: 15_000,
    });

    await page.reload();
    await expect(page.getByText('Cricket update 1')).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText('Football update 1')).not.toBeVisible({
      timeout: 15_000,
    });

    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Football', exact: true })
        .getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked({ timeout: 15_000 });

    await setTopicPreference(page, 'Football', 'Normal'); // restore default
  });

  test('setting a topic to Priority persists across a reload', async ({
    page,
  }) => {
    // Each Save rebuilds the reader's briefing in the request, which takes a
    // few seconds now that the e2e seed computes story candidates (KER-180).
    // Two saves, a login and several /news loads don't fit in the default 30s.
    test.slow();
    await setTopicPreference(page, 'Cricket', 'Priority');

    await page.reload();
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Cricket' })
        .getByRole('radio', { name: 'Cricket: Priority' }),
    ).toBeChecked();

    await setTopicPreference(page, 'Cricket', 'Normal'); // restore default
  });

  test('loads further pages as the user scrolls (infinite scroll)', async ({
    page,
  }) => {
    // A small viewport keeps the 10 initially-loaded items taller than the
    // window, so the bottom sentinel starts off-screen and only enters view
    // once the test explicitly scrolls, the same way a real user would.
    // (beforeEach already navigated to /news.)
    await page.setViewportSize({ width: 400, height: 500 });

    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(items).toHaveCount(20);

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(items).toHaveCount(30);
  });
});
