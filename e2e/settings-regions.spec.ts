import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Same isolation scheme as news-topics.spec.ts: these tests mutate the
// user's selected_regions rows, so each browser project logs in as its own
// pre-seeded fixture account (backend/scripts/seed_user.py) and the file runs
// serially within a project. Every test starts from "nothing set anywhere"
// (see resetRegionPreferences / beforeEach).
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-settings-regions-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See news-topics.spec.ts's login for why this waits for the feed itself
  // to render, not just the URL.
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

// PUT replaces every stored region row wholesale
// (api/crud/regions.py's replace_region_preferences), so an empty list puts
// the account back to "nothing set anywhere" however the previous run ended.
const resetRegionPreferences = async (page: Page) => {
  await page.request.put('/api/users/me/regions', {
    data: { preferences: [] },
  });
};

// Reach the Regions tab through the app's own links rather than page.goto(),
// for the same mid-navigation race news-topics.spec.ts's setTopicPreference
// describes.
const openRegionsTab = async (page: Page) => {
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  // Let the Topics tab finish rendering before switching tabs: clicking
  // Regions while that navigation is still settling makes Firefox/WebKit
  // wait on it until the test times out.
  await expect(
    page.getByRole('heading', { name: 'Topics', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  await page.getByRole('link', { name: 'Regions', exact: true }).click();
  await expect(page).toHaveURL(/tab=regions/);
  await expect(
    page.getByRole('heading', { name: 'Regions', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  // The sections replace "Loading regions…" once /me/regions resolves.
  await expect(
    page.getByRole('heading', { name: 'Alliances', level: 3 }),
  ).toBeVisible({ timeout: 15_000 });
};

const areaToggle = (page: Page, area: string) =>
  page.getByRole('button', { name: `Toggle ${area}`, exact: true });

const expandArea = async (page: Page, area: string) => {
  const toggle = areaToggle(page, area);
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') {
    await toggle.click();
  }
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
};

// An area card's header: its toggle, name and "N countries · M set" summary.
const areaHeader = (page: Page, area: string) =>
  areaToggle(page, area).locator('..');

// A region's row is the element holding its level control (RegionRow), so
// its effect label ("More stories", "Default", …) is scoped to that region.
const row = (page: Page, region: string) =>
  page
    .getByRole('group', { name: `${region} level`, exact: true })
    .locator('..');

const level = (page: Page, region: string, name: string) =>
  page.getByRole('button', { name: `${region}: ${name}`, exact: true });

const save = async (page: Page) => {
  await page.getByRole('button', { name: 'Save' }).click();
  // See news-topics.spec.ts's setTopicPreference for the longer timeout.
  await expect(
    page.getByRole('button', { name: 'Saving…' }),
  ).not.toBeVisible({ timeout: 15_000 });
};

test.describe.configure({ mode: 'serial' });

test.describe('regions settings', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await resetRegionPreferences(page);
    await page.goto('/news');
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test.afterAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await resetRegionPreferences(page);
    await page.close();
  });

  test('opens with nothing set, every area collapsed and Save disabled', async ({
    page,
  }) => {
    await openRegionsTab(page);

    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
    await expect(page.getByRole('button', { name: 'Discard' })).toBeDisabled();
    for (const area of ['Africa', 'Europe', 'North America']) {
      await expect(areaToggle(page, area)).toHaveAttribute(
        'aria-expanded',
        'false',
      );
    }
  });

  test('lists the EU and NATO as alliances, and areas have no level of their own', async ({
    page,
  }) => {
    await openRegionsTab(page);

    for (const alliance of ['EU', 'NATO']) {
      await expect(level(page, alliance, 'Normal')).toHaveAttribute(
        'data-state',
        'default',
      );
    }
    await expect(
      page.getByRole('heading', { name: 'Europe', level: 4 }),
    ).toBeVisible();
    await expect(
      page.getByRole('group', { name: 'Europe level', exact: true }),
    ).toHaveCount(0);
  });

  test('setting the EU leaves its member countries at Default', async ({
    page,
  }) => {
    await openRegionsTab(page);

    await level(page, 'EU', 'Priority').click();
    await expect(row(page, 'EU')).toContainText('More stories');

    await expandArea(page, 'Europe');
    await expect(row(page, 'France')).toContainText('Default');
    await expect(level(page, 'France', 'Normal')).toHaveAttribute(
      'data-state',
      'default',
    );
    await expect(areaHeader(page, 'Europe')).not.toContainText('set');
  });

  test('clicking a set level again puts the region back to Normal', async ({
    page,
  }) => {
    await openRegionsTab(page);
    await expandArea(page, 'Europe');

    await level(page, 'Spain', 'Fewer').click();
    await expect(row(page, 'Spain')).toContainText('Fewer stories');
    await expect(areaHeader(page, 'Europe')).toContainText('· 1 set');
    await expect(page.getByRole('button', { name: 'Save' })).toBeEnabled();

    await level(page, 'Spain', 'Fewer').click();
    await expect(row(page, 'Spain')).toContainText('Default');
    await expect(areaHeader(page, 'Europe')).not.toContainText('set');
    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  test('Discard reverts unsaved changes', async ({ page }) => {
    await openRegionsTab(page);
    await level(page, 'NATO', 'Fewer').click();
    await expect(row(page, 'NATO')).toContainText('Fewer stories');

    await page.getByRole('button', { name: 'Discard' }).click();

    await expect(row(page, 'NATO')).toContainText('Default');
    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  test('saved settings survive a reload', async ({ page }) => {
    await openRegionsTab(page);
    await level(page, 'EU', 'Priority').click();
    await expandArea(page, 'Europe');
    await level(page, 'France', 'Fewer').click();

    await save(page);
    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled({
      timeout: 15_000,
    });

    await page.reload();
    await expect(
      page.getByRole('heading', { name: 'Alliances', level: 3 }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(level(page, 'EU', 'Priority')).toHaveAttribute(
      'data-state',
      'set',
    );
    // Cards always start collapsed; the summary still shows what's set.
    await expect(areaToggle(page, 'Europe')).toHaveAttribute(
      'aria-expanded',
      'false',
    );
    await expect(areaHeader(page, 'Europe')).toContainText('· 1 set');
    await expandArea(page, 'Europe');
    await expect(level(page, 'France', 'Fewer')).toHaveAttribute(
      'data-state',
      'set',
    );
  });
});
