import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Uses up this account's whole monthly summary quota, so it gets its own
// pre-seeded fixture account per browser project (see
// backend/scripts/seed_user.py) -- see news-summary.spec.ts for why.
const TEST_PASSWORD = 'super-secret-1';
const MONTHLY_LIMIT = 10;

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-summary-limit-${testInfo.project.name}@keryx.news`;

// Same trick as news-summary.spec.ts: with every tag muted, generation
// skips the LLM and completes almost immediately.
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
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

type Latest = {
  summary: { status: string } | null;
  quota: { can_generate: boolean; used: number; limit: number };
};

const latest = async (page: Page): Promise<Latest> =>
  (await (await page.request.get('/api/summaries/latest')).json()) as Latest;

// Generates through the API until the quota is used up, waiting for each
// summary to leave `pending` -- asking again while one is pending just
// returns it and doesn't count. Starts from the current quota so a Playwright
// retry (the DB is only reseeded once per run) does zero or fewer iterations.
const useUpQuota = async (page: Page) => {
  while ((await latest(page)).quota.can_generate) {
    const response = await page.request.post('/api/summaries');
    expect(response.status()).toBe(202);
    await expect
      .poll(async () => (await latest(page)).summary?.status, {
        timeout: 20_000,
      })
      .not.toBe('pending');
  }
};

test.describe('news summary monthly limit', () => {
  test('blocks generating once the monthly limit is reached', async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    await login(page, emailFor(testInfo));
    await muteAllTags(page);

    await useUpQuota(page);

    const { quota } = await latest(page);
    expect(quota).toMatchObject({
      can_generate: false,
      used: MONTHLY_LIMIT,
      limit: MONTHLY_LIMIT,
    });
    expect((await page.request.post('/api/summaries')).status()).toBe(429);

    await page.goto('/news');
    await page.getByRole('tab', { name: /^Summary/ }).click();
    await expect(
      page.getByText(/^Monthly limit reached · resets /),
    ).toBeVisible({ timeout: 15_000 });
  });
});
