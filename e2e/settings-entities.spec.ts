import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Same isolation scheme as settings-regions.spec.ts: these tests change the
// user's entity rules, so each browser project logs in as its own pre-seeded
// fixture account (backend/scripts/seed_user.py) and the file runs serially
// within a project. The entities come from backend/scripts/seed_entities.py,
// which gives them fixed ids.
const TEST_PASSWORD = 'super-secret-1';

const ADA = { id: 'e2e00000-0000-4000-8000-000000000001', name: 'Ada Lovelace' };
const GRACE = { id: 'e2e00000-0000-4000-8000-000000000002', name: 'Grace Hopper' };
const ALAN = { id: 'e2e00000-0000-4000-8000-000000000003', name: 'Alan Turing' };
const ALL = [ADA, GRACE, ALAN];

const emailFor = (testInfo: TestInfo) =>
  `e2e-settings-entities-${testInfo.project.name}@keryx.news`;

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
  for (const entity of ALL) {
    await page.request.delete(`/api/users/me/entities/${entity.id}`);
  }
};

// Reach the Entities tab through the app's own links rather than
// page.goto(), for the mid-navigation race settings-regions.spec.ts's
// openRegionsTab describes.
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

const group = (page: Page, title: 'Following' | 'Less' | 'Muted') =>
  page.getByRole('region', { name: title, exact: true });

test.describe.configure({ mode: 'serial' });

test.describe('entities settings', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await resetEntityRules(page);
    await page.goto('/news');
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

  test('shows the empty state when no rules are set', async ({ page }) => {
    await openEntitiesTab(page);

    await expect(
      page.getByText("You haven't followed, lowered or muted any entities yet."),
    ).toBeVisible();
    await expect(page.getByRole('button', { name: 'Save' })).toHaveCount(0);
  });

  test('lists rules set through the API under their groups', async ({ page }) => {
    await setRule(page, ADA.id, 'follow');
    await setRule(page, GRACE.id, 'less');
    await setRule(page, ALAN.id, 'mute');

    await openEntitiesTab(page);

    await expect(group(page, 'Following')).toContainText(ADA.name);
    await expect(group(page, 'Less')).toContainText(GRACE.name);
    await expect(group(page, 'Muted')).toContainText(ALAN.name);
  });

  test('removing a rule takes it off the page and off the account', async ({
    page,
  }) => {
    await setRule(page, ADA.id, 'follow');
    await setRule(page, ALAN.id, 'mute');

    await openEntitiesTab(page);
    await page.getByRole('button', { name: `Remove ${ALAN.name}` }).click();

    await expect(group(page, 'Muted')).toHaveCount(0, { timeout: 15_000 });
    await expect(group(page, 'Following')).toContainText(ADA.name);

    const response = await page.request.get('/api/users/me/entities');
    const body = (await response.json()) as {
      entities: { entity: { id: string } }[];
    };
    expect(body.entities.map((e) => e.entity.id)).toEqual([ADA.id]);

    await page.reload();
    await expect(
      page.getByRole('heading', { name: 'Entities', level: 2 }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(group(page, 'Following')).toContainText(ADA.name);
    await expect(page.getByText(ALAN.name)).toHaveCount(0);
  });

  const searchField = (page: Page) =>
    page.getByRole('combobox', {
      name: 'Follow a person, team or organisation',
    });

  test('searching for an entity and picking it follows it', async ({ page }) => {
    await openEntitiesTab(page);

    await searchField(page).fill('Ada');
    const option = page.getByRole('option', { name: /Ada Lovelace/ });
    await expect(option).toBeVisible({ timeout: 15_000 });
    await expect(option).toContainText('1 article');
    await option.click();

    await expect(searchField(page)).toHaveValue('');
    await expect(group(page, 'Following')).toContainText(ADA.name, {
      timeout: 15_000,
    });

    const response = await page.request.get('/api/users/me/entities');
    const body = (await response.json()) as {
      entities: { entity: { id: string }; rule: string }[];
    };
    expect(body.entities).toEqual([
      expect.objectContaining({ entity: expect.objectContaining({ id: ADA.id }), rule: 'follow' }),
    ]);
  });

  test('follows with the keyboard and shows an existing rule in the suggestions', async ({
    page,
  }) => {
    await setRule(page, ALAN.id, 'mute');
    await openEntitiesTab(page);

    await searchField(page).fill('Ala');
    const option = page.getByRole('option', { name: /Alan Turing/ });
    await expect(option).toBeVisible({ timeout: 15_000 });
    await expect(option).toContainText('Muted');

    await searchField(page).press('Enter');

    await expect(group(page, 'Following')).toContainText(ALAN.name, {
      timeout: 15_000,
    });
    await expect(group(page, 'Muted')).toHaveCount(0);
  });
});
