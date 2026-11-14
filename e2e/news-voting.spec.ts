import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Casting a vote mutates persistent per-user state (the `votes` table), so
// this file logs in as a dedicated, pre-seeded fixture account per browser
// project (see backend/scripts/seed_user.py) instead of sharing the
// read-only seeded fixture -- keeping it isolated from the
// chromium/firefox/webkit projects `just e2e` runs in parallel.
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-voting-${testInfo.project.name}@keryx.news`;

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
  // See setTopicPreference in news-topics.spec.ts for why this needs a
  // longer-than-default timeout under parallel-worker CPU contention.
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// Unlike a freshly-registered-per-run account, this fixture account
// persists across every `just e2e`/single-test invocation until the next
// full `just e2e-db-reset` -- so a vote left over from an earlier run would
// otherwise make this run's "clicking Upvote colours the arrow" assertions
// start from the wrong state. Both tests below only ever touch the first
// two feed items, so clearing votes on just those (DELETE is a no-op if
// there's nothing to clear) is enough to guarantee a clean slate.
const clearVotes = async (page: Page) => {
  const response = await page.request.get('/api/news?limit=2&offset=0');
  const { items } = (await response.json()) as { items: { id: string }[] };
  for (const item of items) {
    await page.request.delete(`/api/news/${item.id}/vote`);
  }
};

test.describe('news voting', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await clearVotes(page);
    await page.close();
  });

  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await page.goto('/news?tab=recent');
  });

  test('an upvote colours the arrow, survives a reload, and can flip to a downvote', async ({
    page,
  }) => {
    const firstItem = page.getByRole('listitem').first();
    await expect(firstItem).toBeVisible();
    const title = ((await firstItem.getByRole('link').textContent()) ?? '').trim();

    await firstItem.getByRole('button', { name: 'Upvote' }).click();
    // Bumped timeouts below: each follows a click that triggers an async
    // mutation + refetch, which the default 5s expect timeout can miss
    // under parallel-worker CPU contention (see setTopicPreference in
    // news-topics.spec.ts for the same rationale).
    await expect(
      firstItem.getByRole('button', { name: 'Upvote' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });

    await page.reload();
    const item = page
      .getByRole('listitem')
      .filter({ hasText: title })
      .first();
    await expect(item.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'true',
      { timeout: 15_000 },
    );

    await item.getByRole('button', { name: 'Downvote' }).click();
    await expect(
      item.getByRole('button', { name: 'Downvote' }),
    ).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 });
    await expect(item.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'false',
      { timeout: 15_000 },
    );
  });

  test('clicking the active arrow again clears the vote, and it stays cleared after a reload', async ({
    page,
  }) => {
    // A different row than the test above, so the two can run in parallel
    // without fighting over the same entry's vote.
    const row = page.getByRole('listitem').nth(1);
    await expect(row).toBeVisible();
    const title = ((await row.getByRole('link').textContent()) ?? '').trim();

    const upvote = row.getByRole('button', { name: 'Upvote' });
    await upvote.click();
    await expect(upvote).toHaveAttribute('aria-pressed', 'true', {
      timeout: 15_000,
    });

    await upvote.click();
    await expect(upvote).toHaveAttribute('aria-pressed', 'false', {
      timeout: 15_000,
    });

    await page.reload();
    const item = page.getByRole('listitem').filter({ hasText: title }).first();
    await expect(item.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'false',
      { timeout: 15_000 },
    );
    await expect(
      item.getByRole('button', { name: 'Downvote' }),
    ).toHaveAttribute('aria-pressed', 'false', { timeout: 15_000 });
  });
});
