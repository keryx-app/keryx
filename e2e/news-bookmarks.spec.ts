import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Bookmarking mutates persistent per-user state (the `bookmarks` table), so
// this file logs in as a dedicated, pre-seeded fixture account per browser
// project (see backend/scripts/seed_user.py) instead of sharing the
// read-only seeded fixture -- keeping it isolated from the
// chromium/firefox/webkit projects `just e2e` runs in parallel.
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-bookmarks-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See news-voting.spec.ts's login() for why this waits on the feed
  // heading rather than just the URL.
  await expect(page).toHaveURL(/\/news$/);
  // See setTopicPreference in news-topics.spec.ts for why this needs a
  // longer-than-default timeout under parallel-worker CPU contention.
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Unlike a freshly-registered-per-run account, this fixture account
// persists across every `just e2e`/single-test invocation until the next
// full `just e2e-db-reset` -- so a bookmark left over from an earlier run
// would otherwise make e.g. "Add bookmark" on the first item unfindable
// (it's already "Remove bookmark"). Clearing every bookmark up front keeps
// each test's assumption of a clean slate true regardless of DB-reset
// cadence. Votes are cleared on each bookmarked entry first, since the
// only votes this account ever casts are on entries it bookmarked (the
// Bookmarked-tab voting test below), and DELETE is a no-op without one.
const clearBookmarksAndVotes = async (page: Page) => {
  for (;;) {
    const response = await page.request.get(
      '/api/news/bookmarks?limit=100&offset=0',
    );
    const { items } = (await response.json()) as { items: { id: string }[] };
    if (items.length === 0) return;
    for (const item of items) {
      await page.request.delete(`/api/news/${item.id}/vote`);
      await page.request.delete(`/api/news/${item.id}/bookmarks`);
    }
  }
};

// All 6 tests below share one fixture account (see emailFor), and the last
// one asserts an exact Bookmarked-tab count -- a number that's only
// well-defined if nothing else is concurrently bookmarking/unbookmarking on
// this same account while it reads and asserts. Serializing keeps that
// correct without needing every other test to also account for siblings
// mutating the same shared total (same rationale as news-topics.spec.ts).
test.describe.configure({ mode: 'serial' });

test.describe('news bookmarks', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await clearBookmarksAndVotes(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await page.goto('/news');
  });

  // The inactive tab's panel can briefly remain mounted (and thus
  // queryable) right after switching tabs, so a bare page.getByRole
  // ('listitem') can match the same-titled entry in both panels at once.
  // Scoping to the panel by its accessible name (inherited from its tab
  // via aria-labelledby) keeps every lookup unambiguous regardless of
  // that unmount timing.
  const recentPanel = (page: Page) =>
    page.getByRole('tabpanel', { name: 'Recent news' });
  const bookmarkedPanel = (page: Page) =>
    page.getByRole('tabpanel', { name: /^Bookmarked/ });

  test('bookmarking an entry colours the icon gold, survives a reload, and adds it to the Bookmarked tab', async ({
    page,
  }) => {
    const firstItem = recentPanel(page).getByRole('listitem').first();
    await expect(firstItem).toBeVisible();
    const title = (
      (await firstItem.getByRole('link').textContent()) ?? ''
    ).trim();

    const bookmarkButton = firstItem.getByRole('button', {
      name: 'Add bookmark',
    });
    await bookmarkButton.click();
    const removeButton = firstItem.getByRole('button', {
      name: 'Remove bookmark',
    });
    // Bumped timeouts below: each follows a click that triggers an async
    // mutation + refetch, which the default 5s expect timeout can miss
    // under parallel-worker CPU contention (see setTopicPreference in
    // news-topics.spec.ts for the same rationale).
    await expect(removeButton).toHaveAttribute('aria-pressed', 'true', {
      timeout: 15_000,
    });
    await expect(removeButton).toHaveCSS('color', 'rgb(199, 172, 132)', {
      timeout: 15_000,
    });

    await page.reload();
    const item = recentPanel(page)
      .getByRole('listitem')
      .filter({ hasText: title })
      .first();
    await expect(
      item.getByRole('button', { name: 'Remove bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    // Bumped timeout: guards against parallel-worker CPU contention (see
    // setTopicPreference in news-topics.spec.ts for the same rationale).
    await expect(
      bookmarkedPanel(page).getByRole('listitem').filter({ hasText: title }),
    ).toBeVisible({ timeout: 15_000 });
  });

  test('removing a bookmark from Recent news clears the icon and removes it from the Bookmarked tab', async ({
    page,
  }) => {
    // A different row than the test above, so each test's assertions stay
    // about its own entry regardless of residual state an earlier test in
    // this serial file left behind.
    const row = recentPanel(page).getByRole('listitem').nth(1);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();

    await row.getByRole('button', { name: 'Add bookmark' }).click();
    const removeButton = row.getByRole('button', { name: 'Remove bookmark' });
    await expect(removeButton).toHaveAttribute('aria-pressed', 'true', {
      timeout: 15_000,
    });

    await removeButton.click();
    await expect(
      row.getByRole('button', { name: 'Add bookmark' }),
    ).toHaveAttribute('aria-pressed', 'false', { timeout: 15_000 });

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    // Bumped timeout: guards against parallel-worker CPU contention (see
    // setTopicPreference in news-topics.spec.ts for the same rationale).
    await expect(
      bookmarkedPanel(page).getByRole('listitem').filter({ hasText: title }),
    ).toHaveCount(0, { timeout: 15_000 });
  });

  test('removing a bookmark directly from the Bookmarked tab removes it from that list', async ({
    page,
  }) => {
    const row = recentPanel(page).getByRole('listitem').nth(2);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();
    await row.getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      row.getByRole('button', { name: 'Remove bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    // Bumped timeouts below: guards against parallel-worker CPU contention
    // (see setTopicPreference in news-topics.spec.ts for the same
    // rationale).
    const bookmarkedRow = bookmarkedPanel(page)
      .getByRole('listitem')
      .filter({ hasText: title });
    await expect(bookmarkedRow).toBeVisible({ timeout: 15_000 });

    await bookmarkedRow
      .getByRole('button', { name: 'Remove bookmark' })
      .click();
    await expect(
      bookmarkedPanel(page).getByRole('listitem').filter({ hasText: title }),
    ).toHaveCount(0, { timeout: 15_000 });
  });

  test('bookmarking, unbookmarking and voting update the Bookmarked tab without refetching it', async ({
    page,
  }) => {
    // Rows 0-7 are used by the other tests in this file.
    const rows = recentPanel(page).getByRole('listitem');
    const keptRow = rows.nth(8);
    const removedRow = rows.nth(9);
    await expect(removedRow).toBeVisible();
    const keptTitle = (
      (await keptRow.getByRole('link').textContent()) ?? ''
    ).trim();
    const removedTitle = (
      (await removedRow.getByRole('link').textContent()) ?? ''
    ).trim();

    // KER-124: from here on, every change to the Bookmarked tab must come
    // from the optimistic cache patch, not a refetch of the list.
    // The zero-refetch assertion relies on the Bookmarked panel remounting
    // within useBookmarkedNews's 60s staleTime.
    let bookmarkListRequests = 0;
    page.on('request', (request) => {
      if (
        request.method() === 'GET' &&
        new URL(request.url()).pathname === '/api/news/bookmarks'
      ) {
        bookmarkListRequests += 1;
      }
    });

    await keptRow.getByRole('button', { name: 'Add bookmark' }).click();
    await removedRow.getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      removedRow.getByRole('button', { name: 'Remove bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true');

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    const bookmarkedRows = bookmarkedPanel(page).getByRole('listitem');
    await expect(bookmarkedRows.filter({ hasText: keptTitle })).toBeVisible();
    const removedBookmark = bookmarkedRows.filter({ hasText: removedTitle });
    await expect(removedBookmark).toBeVisible();

    const countBefore = await bookmarkedRows.count();
    await removedBookmark
      .getByRole('button', { name: 'Remove bookmark' })
      .click();
    // Default timeout on purpose: the row goes as soon as it's clicked.
    await expect(removedBookmark).toHaveCount(0);
    await expect(bookmarkedRows).toHaveCount(countBefore - 1);

    const keptBookmark = bookmarkedRows.filter({ hasText: keptTitle });
    const upvote = keptBookmark.getByRole('button', { name: 'Upvote' });
    await upvote.click();
    await expect(upvote).toHaveAttribute('aria-pressed', 'true');

    // The feed shows the same state without a refetch either.
    await page.getByRole('tab', { name: 'Recent news' }).click();
    await expect(
      recentPanel(page)
        .getByRole('listitem')
        .filter({ hasText: removedTitle })
        .first()
        .getByRole('button', { name: 'Add bookmark' }),
    ).toHaveAttribute('aria-pressed', 'false');

    expect(bookmarkListRequests).toBe(0);
  });

  test('voting from the Bookmarked tab colours the arrow, shows in Recent news, and survives a reload', async ({
    page,
  }) => {
    // Rows 0-4 are used by the other tests in this file.
    const row = recentPanel(page).getByRole('listitem').nth(5);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();
    await row.getByRole('button', { name: 'Add bookmark' }).click();
    // Bumped timeouts below: each follows a click that triggers an async
    // mutation + refetch, which the default 5s expect timeout can miss
    // under parallel-worker CPU contention (see setTopicPreference in
    // news-topics.spec.ts for the same rationale).
    await expect(
      row.getByRole('button', { name: 'Remove bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    const bookmarkedRow = bookmarkedPanel(page)
      .getByRole('listitem')
      .filter({ hasText: title });
    await expect(bookmarkedRow).toBeVisible({ timeout: 15_000 });

    const upvote = bookmarkedRow.getByRole('button', { name: 'Upvote' });
    await expect(upvote).toHaveAttribute('aria-pressed', 'false');
    await upvote.click();
    // KER-125: the request succeeded but the arrow stayed uncoloured,
    // because only the Recent news cache was patched.
    await expect(upvote).toHaveAttribute('aria-pressed', 'true', {
      timeout: 15_000,
    });

    // Same vote, other list: the Recent news cache must agree without a
    // refetch.
    await page.getByRole('tab', { name: 'Recent news' }).click();
    await expect(
      recentPanel(page)
        .getByRole('listitem')
        .filter({ hasText: title })
        .first()
        .getByRole('button', { name: 'Upvote' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });

    await page.reload();
    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    const reloadedRow = bookmarkedPanel(page)
      .getByRole('listitem')
      .filter({ hasText: title });
    await expect(
      reloadedRow.getByRole('button', { name: 'Upvote' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });

    // Flipping to a downvote from the Bookmarked tab updates both arrows.
    await reloadedRow.getByRole('button', { name: 'Downvote' }).click();
    await expect(
      reloadedRow.getByRole('button', { name: 'Downvote' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });
    await expect(
      reloadedRow.getByRole('button', { name: 'Upvote' }),
    ).toHaveAttribute('aria-pressed', 'false', { timeout: 15_000 });
  });

  test('the Bookmarked tab shows a count badge matching the number of bookmarks', async ({
    page,
  }) => {
    const rows = recentPanel(page).getByRole('listitem');
    await expect(rows.first()).toBeVisible();

    // The badge counts every bookmark on this account, and the first test
    // in this serial file leaves its own bookmark in place (the other two
    // clean up after themselves) -- so the real starting count here isn't
    // necessarily 0. Reading it first and asserting the badge advances by
    // exactly 1 (then 2) keeps this correct regardless of what order the
    // tests above left the account in.
    const bookmarksResponse = await page.request.get(
      '/api/news/bookmarks?limit=1&offset=0',
    );
    const { pagination } = (await bookmarksResponse.json()) as {
      pagination: { total: number };
    };
    const initialCount = pagination.total;

    await rows.nth(3).getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      page.getByRole('tab', { name: `Bookmarked ${initialCount + 1}` }),
    ).toBeVisible({
      timeout: 15_000,
    });

    await rows.nth(4).getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      page.getByRole('tab', { name: `Bookmarked ${initialCount + 2}` }),
    ).toBeVisible({
      timeout: 15_000,
    });
  });

  test('the Bookmarked tab lists the oldest bookmark first', async ({
    page,
  }) => {
    const rows = recentPanel(page).getByRole('listitem');
    await expect(rows.nth(7)).toBeVisible();

    const olderTitle = (
      (await rows.nth(6).getByRole('link').textContent()) ?? ''
    ).trim();
    const newerTitle = (
      (await rows.nth(7).getByRole('link').textContent()) ?? ''
    ).trim();

    // Bookmarked in this order, so olderTitle has the earlier bookmark
    // timestamp. Waiting for each button to flip before clicking the next
    // keeps the two POSTs (and so their created_at values) in sequence.
    await rows.nth(6).getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      rows.nth(6).getByRole('button', { name: 'Remove bookmark' }),
    ).toBeVisible({ timeout: 15_000 });
    await rows.nth(7).getByRole('button', { name: 'Add bookmark' }).click();
    await expect(
      rows.nth(7).getByRole('button', { name: 'Remove bookmark' }),
    ).toBeVisible({ timeout: 15_000 });

    await page.getByRole('tab', { name: /^Bookmarked/ }).click();
    const bookmarkedRows = bookmarkedPanel(page).getByRole('listitem');
    // Bumped timeout: guards against parallel-worker CPU contention (see
    // setTopicPreference in news-topics.spec.ts for the same rationale).
    await expect(bookmarkedRows.filter({ hasText: newerTitle })).toBeVisible({
      timeout: 15_000,
    });

    // Earlier tests in this serial file leave bookmarks of their own, so
    // only the relative order of these two is asserted, not their absolute
    // positions. They are the two newest bookmarks, so with oldest-first
    // they sit at the end of the list -- still inside the first page (10)
    // given how few bookmarks this file creates.
    // Polled so a mid-refetch list is re-read instead of failing the test.
    await expect
      .poll(
        async () => {
          const titles = (
            await bookmarkedRows.getByRole('link').allTextContents()
          ).map((title) => title.trim());
          const olderIndex = titles.indexOf(olderTitle);
          return olderIndex >= 0 && olderIndex < titles.indexOf(newerTitle);
        },
        { timeout: 15_000 },
      )
      .toBe(true);
  });
});
