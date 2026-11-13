import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Generating a summary mutates persistent per-user state (the `summaries`
// table, User.last_seen_at) and this file also mutes every tag for its user
// -- like e2e/news-groups.spec.ts -- so it logs in as a dedicated,
// pre-seeded fixture account per browser project (see
// backend/scripts/seed_user.py) instead of sharing the read-only seeded
// fixture, keeping it isolated from the chromium/firefox/webkit projects
// `just e2e` runs in parallel.
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-summary-${testInfo.project.name}@keryx.news`;

// Muting every tag makes the summary's candidate window empty regardless of
// what's seeded -- generate_summary_content then skips the LLM call
// entirely (see backend/api/services/summaries.py) and the summary
// completes straight to the empty-window state. That keeps this file fast
// and deterministic without depending on a real Anthropic API key (CI's is
// a placeholder -- see .github/workflows/continuous-deployment.yml).
const muteAllTags = async (page: Page) => {
  const response = await page.request.get('/api/users/me/tags');
  const { tags } = (await response.json()) as { tags: { id: string }[] };
  const preferences = tags.map((tag) => ({
    tag_id: tag.id,
    preference: 'muted',
  }));
  await page.request.put('/api/users/me/tags', { data: { preferences } });
};

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/);
  // See setTopicPreference in news-topics.spec.ts for why this needs a
  // longer-than-default timeout under parallel-worker CPU contention.
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Generating a summary is a one-shot action for this account -- there's no
// endpoint to reset it once a test has triggered it, unlike bookmarks/
// votes/tag preferences elsewhere in this suite (see clearBookmarks in
// news-bookmarks.spec.ts for that pattern). The two tests below that
// generate one would otherwise race each other for which gets to see "no
// summary yet": whichever runs second always finds the button already
// gone, consistently -- not a flaky timing issue, since there's no later
// state for a retry to catch up to. Serializing fixes the race; "a
// completed summary persists across a reload" below is also rewritten to
// rely on the generation test immediately before it rather than generating
// its own.
test.describe.configure({ mode: 'serial' });

test.describe('news summary digest', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await muteAllTags(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await page.goto('/news');
    await page.getByRole('tab', { name: /^Summary/ }).click();
  });

  test('shows the Generate summary control when no summary exists yet', async ({
    page,
  }) => {
    await expect(
      page.getByText('Catch up on the latest news'),
    ).toBeVisible();
    await expect(page.getByText('No summary generated yet')).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Generate summary' }),
    ).toBeVisible();
    await expect(page.getByText('10 of 10 left this month')).toBeVisible();
  });

  test('generating completes automatically over SSE, without a reload, to the empty-window state', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Generate summary' }).click();

    // The button disappears the moment the card flips to its pending/
    // loading state -- the same card, no navigation involved.
    await expect(
      page.getByRole('button', { name: 'Generate summary' }),
    ).not.toBeVisible();
    await expect(
      page.getByText('Catch up on the latest news'),
    ).toBeVisible();

    // No candidates in this user's window (every tag is muted), so
    // generation skips the LLM call and completes almost immediately --
    // this only needs to wait on the real Inngest run + the SSE message
    // round-trip, not an LLM response. A generous timeout absorbs CI's
    // shared-worker slowness (see playwright.config.ts's workers comment)
    // without masking a genuinely broken realtime path.
    await expect(
      page.getByText('Nothing new since your last visit.'),
    ).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText('9 of 10 left this month')).toBeVisible({
      timeout: 15_000,
    });
  });

  test('a completed summary persists across a reload', async ({ page }) => {
    // Relies on the previous (serial) test having already generated this
    // account's one summary -- see the describe-level comment above for
    // why this doesn't generate its own.
    await expect(
      page.getByText('Nothing new since your last visit.'),
    ).toBeVisible({ timeout: 15_000 });

    await page.reload();
    // The tab is kept in the URL (?tab=summary) across a reload; clicking
    // the already-active tab is a harmless no-op that keeps this robust.
    await page.getByRole('tab', { name: /^Summary/ }).click();

    // See setTopicPreference in news-topics.spec.ts for why this needs a
    // longer-than-default timeout under parallel-worker CPU contention.
    await expect(
      page.getByText('Nothing new since your last visit.'),
    ).toBeVisible({ timeout: 15_000 });
    await expect(
      page.getByRole('button', { name: 'Generate summary' }),
    ).not.toBeVisible({ timeout: 15_000 });
  });

  test('the Summary tab shows a stale clock once topic preferences change', async ({
    page,
  }) => {
    // Just generated by the serial tests above, so not stale yet.
    await expect(page.getByRole('tab', { name: 'Summary' })).toBeVisible({
      timeout: 15_000,
    });

    // Re-saving preferences stamps preferences_updated_at even with no
    // actual change (see backend/api/crud/users.py), which marks the
    // summary stale for the preferences_changed reason.
    await muteAllTags(page);
    await page.reload();

    await expect(
      page.getByRole('tab', { name: 'Summary (out of date)' }),
    ).toBeVisible({ timeout: 15_000 });
  });
});
