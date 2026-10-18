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
  // The tree replaces "Loading regions…" once /me/regions resolves.
  await expect(
    page.getByRole('heading', { name: 'Europe', level: 3 }),
  ).toBeVisible({ timeout: 15_000 });
};

const expandCard = async (page: Page, broadRegion: string) => {
  const toggle = page.getByRole('button', {
    name: `Toggle ${broadRegion}`,
    exact: true,
  });
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') {
    await toggle.click();
  }
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
};

// A region's row is the element holding its level control (RegionRow), so
// its source line ("Inherited from Europe", …) is scoped to that region.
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

  test('opens from the settings sidebar with nothing set and Save disabled', async ({
    page,
  }) => {
    await openRegionsTab(page);

    await expect(
      page.getByRole('link', { name: 'Regions', exact: true }),
    ).toHaveAttribute('aria-current', 'page');
    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
    await expect(page.getByRole('button', { name: 'Discard' })).toBeDisabled();

    // With nothing set anywhere, only the first card (alphabetically) opens.
    await expect(
      page.getByRole('button', { name: 'Toggle Africa', exact: true }),
    ).toHaveAttribute('aria-expanded', 'true');
    await expect(
      page.getByRole('button', { name: 'Toggle Europe', exact: true }),
    ).toHaveAttribute('aria-expanded', 'false');
  });

  test('lays Europe out as blocs, their members, then countries not in a bloc', async ({
    page,
  }) => {
    await openRegionsTab(page);
    await expandCard(page, 'Europe');

    // Seeded catalog, see backend/scripts/data/regions.json.
    await expect(row(page, 'EU')).toContainText('Bloc');
    await expect(row(page, 'Denmark')).toContainText('Not set');
    await expect(
      page.getByText(
        'No country belongs to Nordics. This setting only affects stories about Nordics as a group.',
      ),
    ).toBeVisible();
    await expect(page.getByText('Not in a bloc')).toBeVisible();
    await expect(row(page, 'Norway')).toBeVisible();
    await expect(level(page, 'Denmark', 'Normal')).toHaveAttribute(
      'data-state',
      'default',
    );
  });

  test('countries inherit a broad region setting, and a country can override it', async ({
    page,
  }) => {
    await openRegionsTab(page);
    await expandCard(page, 'Europe');

    await level(page, 'Europe', 'Priority').click();

    await expect(level(page, 'Europe', 'Priority')).toHaveAttribute(
      'data-state',
      'set',
    );
    await expect(row(page, 'Europe')).toContainText(
      /Set here · applies to \d+ of \d+ countries/,
    );
    // EU members and countries not in a bloc both inherit.
    for (const country of ['France', 'Denmark', 'Norway']) {
      await expect(row(page, country)).toContainText('Inherited from Europe');
      await expect(row(page, country)).toContainText('More stories');
      await expect(level(page, country, 'Priority')).toHaveAttribute(
        'data-state',
        'inherited',
      );
    }
    await expect(page.getByRole('button', { name: 'Save' })).toBeEnabled();

    await level(page, 'France', 'Normal').click();

    await expect(row(page, 'France')).toContainText('Overrides Europe');
    await expect(row(page, 'France')).toContainText('Default');
    await expect(row(page, 'Denmark')).toContainText('Inherited from Europe');
  });

  test('clicking a set level again, or Clear, makes the region inherit again', async ({
    page,
  }) => {
    await openRegionsTab(page);
    await expandCard(page, 'Europe');
    await level(page, 'Europe', 'Priority').click();

    await level(page, 'France', 'Fewer').click();
    await expect(row(page, 'France')).toContainText('Overrides Europe');
    await level(page, 'France', 'Fewer').click();
    await expect(row(page, 'France')).toContainText('Inherited from Europe');

    await level(page, 'Spain', 'Fewer').click();
    await expect(row(page, 'Spain')).toContainText('Overrides Europe');
    await page.getByRole('button', { name: 'Clear Spain' }).click();
    await expect(row(page, 'Spain')).toContainText('Inherited from Europe');
  });

  test('Discard reverts unsaved changes', async ({ page }) => {
    await openRegionsTab(page);
    await expandCard(page, 'Europe');
    await level(page, 'Europe', 'Fewer').click();
    await expect(row(page, 'France')).toContainText('Inherited from Europe');

    await page.getByRole('button', { name: 'Discard' }).click();

    await expect(row(page, 'Europe')).toContainText('Not set');
    await expect(row(page, 'France')).toContainText('Not set');
    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  test('saved settings, including an override, survive a reload', async ({
    page,
  }) => {
    await openRegionsTab(page);
    await expandCard(page, 'Europe');
    await level(page, 'Europe', 'Priority').click();
    await level(page, 'France', 'Normal').click();

    await save(page);
    await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled({
      timeout: 15_000,
    });

    await page.reload();
    await expect(
      page.getByRole('heading', { name: 'Europe', level: 3 }),
    ).toBeVisible({ timeout: 15_000 });
    // Europe now holds a setting, so its card opens on its own.
    await expect(
      page.getByRole('button', { name: 'Toggle Europe', exact: true }),
    ).toHaveAttribute('aria-expanded', 'true', { timeout: 15_000 });
    await expect(level(page, 'Europe', 'Priority')).toHaveAttribute(
      'data-state',
      'set',
    );
    await expect(row(page, 'France')).toContainText('Overrides Europe');
    await expect(row(page, 'Germany')).toContainText('Inherited from Europe');
  });
});
