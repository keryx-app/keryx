import { test, expect, type Page } from '@playwright/test';

// The Preferences page on a phone-sized screen (KER-151): every tab has to fit
// the screen width, without the sideways scrolling the old fixed sidebar
// caused. Read-only, so it uses the shared seeded account like news.spec.ts.
const SEEDED_EMAIL = 'test@keryx.news';
const SEEDED_PASSWORD = '123456';

const TABS = ['Topics', 'Regions', 'Entities', 'Feed', 'Newsletter'];

test.use({ viewport: { width: 390, height: 844 } });

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(SEEDED_EMAIL);
  await page.getByLabel('Password').fill(SEEDED_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See news.spec.ts's login for why this waits for the feed itself.
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

const hasHorizontalOverflow = (page: Page) =>
  page.evaluate(
    () =>
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
  );

test.describe('settings: mobile layout', () => {
  test('every Preferences tab fits a phone screen', async ({ page }) => {
    await login(page);
    // Navigate inside the app, like settings-feed.spec.ts: a page.goto right
    // after login can be cancelled by /news still settling.
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Topics', level: 2 }),
    ).toBeVisible({ timeout: 15_000 });

    const nav = page.getByRole('navigation', { name: 'Preferences sections' });
    for (const tab of TABS) {
      await nav.getByRole('link', { name: tab }).click();
      await expect(
        page.getByRole('heading', { name: tab, level: 2 }),
      ).toBeVisible();
      // Let the tab's data load, so the check sees its real content.
      await expect(page.getByText(/^Loading/)).toHaveCount(0, {
        timeout: 15_000,
      });

      await expect(nav.getByRole('link', { name: tab })).toBeInViewport();
      expect(await hasHorizontalOverflow(page)).toBe(false);
    }
  });
});
