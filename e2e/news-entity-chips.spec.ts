import { test, expect, type Locator, type Page, type TestInfo } from '@playwright/test';

// These tests change the user's entity rules, so each browser project logs
// in as its own pre-seeded fixture account (backend/scripts/seed_user.py)
// and the file runs serially within a project. backend/scripts/
// seed_news_entities.py links Ada Lovelace and Grace Hopper to
// "Cricket update 1".
const TEST_PASSWORD = 'super-secret-1';

const ADA = { id: 'e2e00000-0000-4000-8000-000000000001', name: 'Ada Lovelace' };
const GRACE = { id: 'e2e00000-0000-4000-8000-000000000002', name: 'Grace Hopper' };
const ENTRY_TITLE = 'Cricket update 1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-news-entity-chips-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  // See news-bookmarks.spec.ts's login for why this waits for the feed
  // itself to render, not just the URL.
  await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

const setRule = async (
  page: Page,
  entityId: string,
  rule: 'follow' | 'less' | 'mute',
) => {
  const response = await page.request.put(`/api/users/me/entities/${entityId}`, {
    data: { rule },
  });
  expect(response.status()).toBe(200);
};

// DELETE on an entity without a rule is a 204 no-op, so this works however
// the previous run ended.
const resetEntityRules = async (page: Page) => {
  for (const entity of [ADA, GRACE]) {
    await page.request.delete(`/api/users/me/entities/${entity.id}`);
  }
};

// Scope to the All news panel: an inactive tab's panel can stay mounted for
// a moment (see news-bookmarks.spec.ts).
const recentPanel = (page: Page) =>
  page.getByRole('tabpanel', { name: 'All news' });

// Filters the feed to Cricket (four entries) and returns the seeded entry
// that carries the chips.
const openCricketEntry = async (page: Page): Promise<Locator> => {
  await page
    .getByRole('radiogroup', { name: 'Filter news by topic' })
    .getByRole('radio', { name: 'Cricket' })
    .click();
  await expect(page).toHaveURL(/tag=cricket/);
  const entry = recentPanel(page)
    .getByRole('listitem')
    .filter({ has: page.getByRole('link', { name: ENTRY_TITLE, exact: true }) });
  await expect(entry).toBeVisible({ timeout: 15_000 });
  return entry;
};

const chip = (entry: Locator, name: string) =>
  entry
    .getByRole('group', { name: 'Entities' })
    .getByRole('button', { name, exact: true });

// Same route into the Entities tab as settings-entities.spec.ts: through
// the app's own links, not page.goto().
const openEntitiesTab = async (page: Page) => {
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Topics', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  await page.getByRole('link', { name: 'Entities', exact: true }).click();
  await expect(page).toHaveURL(/tab=entities/);
  await expect(
    page.getByRole('heading', { name: 'Entities', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('Loading entities…')).not.toBeVisible({
    timeout: 15_000,
  });
};

test.describe.configure({ mode: 'serial' });

test.describe('entity chips', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await resetEntityRules(page);
    await page.goto('/news?tab=recent');
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test.afterAll(async ({ browser }, testInfo) => {
    const page = await browser.newPage();
    await login(page, emailFor(testInfo));
    await resetEntityRules(page);
    await page.close();
  });

  test('following an entity from a chip lists it on the settings page', async ({
    page,
  }) => {
    const entry = await openCricketEntry(page);

    await chip(entry, ADA.name).click();
    // The chip label changes optimistically, before the PUT finishes, so wait
    // for the save itself before opening settings.
    await Promise.all([
      page.waitForResponse(
        (r) =>
          r.url().includes('/users/me/entities/') &&
          r.request().method() === 'PUT' &&
          r.ok(),
      ),
      page.getByRole('menuitemradio', { name: 'Follow' }).click(),
    ]);

    await expect(chip(entry, `${ADA.name} (following)`)).toBeVisible();

    await openEntitiesTab(page);
    await expect(
      page.getByRole('region', { name: 'Following', exact: true }),
    ).toContainText(ADA.name, { timeout: 15_000 });
  });

  test('a chip with a rule offers Remove rule, which clears it', async ({
    page,
  }) => {
    await setRule(page, GRACE.id, 'less');
    await page.reload();
    const entry = await openCricketEntry(page);

    await chip(entry, `${GRACE.name} (less)`).click();
    await page.getByRole('menuitem', { name: 'Remove rule' }).click();

    await expect(chip(entry, GRACE.name)).toBeVisible({ timeout: 15_000 });
    // The chip turns plain optimistically, before the DELETE finishes, so
    // poll the API rather than reading it once.
    await expect
      .poll(
        async () => {
          const response = await page.request.get('/api/users/me/entities');
          const body = (await response.json()) as { entities: unknown[] };
          return body.entities;
        },
        { timeout: 15_000 },
      )
      .toEqual([]);
  });

  test('chips wrap inside the entry instead of overflowing at 375 px', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    const entry = await openCricketEntry(page);
    await expect(chip(entry, ADA.name)).toBeVisible();

    // Measure the chips, not the whole page: the page-level toolbar
    // ("Topics" link, paywall toggle) already overflows by a few pixels at
    // this width, independent of the chips.
    const overflow = await entry
      .getByRole('group', { name: 'Entities' })
      .evaluate((group) => {
        const viewportWidth = document.documentElement.clientWidth;
        const rights = Array.from(group.querySelectorAll('button')).map(
          (button) => button.getBoundingClientRect().right,
        );
        return Math.max(
          group.scrollWidth - group.clientWidth,
          Math.max(...rights) - viewportWidth,
        );
      });
    expect(overflow).toBeLessThanOrEqual(0);
  });
});
