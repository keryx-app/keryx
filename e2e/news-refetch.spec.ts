import { test, expect, type Page, type Route } from '@playwright/test';

const SEEDED_EMAIL = 'test@keryx.news';
const SEEDED_PASSWORD = '123456';

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(SEEDED_EMAIL);
  await page.getByLabel('Password').fill(SEEDED_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See login in news.spec.ts for why this waits on the heading with a
  // longer-than-default timeout.
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// The feed list endpoint only, not /api/news/bookmarks or per-entry routes.
const isFeedRequest = (url: URL) => url.pathname === '/api/news';

test.describe('news refetch on refocus', () => {
  test('shows a refreshing loader above the feed while it refetches after the window regains focus', async ({
    page,
  }) => {
    const start = Date.now();
    await page.clock.setFixedTime(start);
    await login(page);
    // The feed request only fires once All news is open (Top stories lands first).
    await page.getByRole('tab', { name: 'All news' }).click();
    await expect(page.getByRole('listitem').first()).toBeVisible({
      timeout: 15_000,
    });

    // Hold the refocus refetch until the loader has been asserted.
    let release!: () => void;
    const released = new Promise<void>((resolve) => (release = resolve));
    await page.route(isFeedRequest, async (route: Route) => {
      await released;
      await route.continue();
    });

    // Past the feed's 60s staleTime, then simulate the tab regaining focus.
    await page.clock.setFixedTime(start + 61_000);
    await page.evaluate(() =>
      window.dispatchEvent(new Event('visibilitychange')),
    );

    await expect(page.getByText('Refreshing news…')).toBeVisible();
    // The existing feed stays on screen; no full-page loading state.
    await expect(page.getByRole('listitem').first()).toBeVisible();
    await expect(page.getByText('Loading news…')).not.toBeVisible();

    release();

    await expect(page.getByText('Refreshing news…')).not.toBeVisible({
      timeout: 15_000,
    });
  });
});
