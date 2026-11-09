import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Same isolation scheme as settings-regions.spec.ts: these tests change the
// account's newsletter preference, so each browser project logs in as its own
// pre-seeded fixture account (backend/scripts/seed_user.py) and the file runs
// serially within a project. There are no e2e tests for sending.
const TEST_PASSWORD = 'super-secret-1';

const emailFor = (testInfo: TestInfo) =>
  `e2e-newsletter-${testInfo.project.name}@keryx.news`;

const timeSelect = (page: Page) =>
  page.getByRole('combobox', { name: 'Time', exact: true });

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

// DELETE is idempotent, so every test starts with the newsletter off however
// the previous run ended.
const resetNewsletter = async (page: Page) => {
  const response = await page.request.delete('/api/users/me/newsletter');
  expect(response.ok()).toBe(true);
};

// Reach the tab through the app's own links, as settings-regions.spec.ts does.
const openNewsletterTab = async (page: Page) => {
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Topics', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  await page.getByRole('link', { name: 'Newsletter', exact: true }).click();
  await expect(page).toHaveURL(/tab=newsletter/);
  await expect(
    page.getByRole('heading', { name: 'Newsletter', level: 2 }),
  ).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole('radio', { name: /^Off/ })).toBeVisible({
    timeout: 15_000,
  });
};

const save = async (page: Page) => {
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
};

test.describe.configure({ mode: 'serial' });

test.describe('newsletter settings', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
    await resetNewsletter(page);
    await openNewsletterTab(page);
  });

  test('starts off, with no schedule fields', async ({ page }) => {
    await expect(page.getByRole('radio', { name: /^Off/ })).toBeChecked();
    await expect(page.getByText('Your newsletter is off.')).toBeVisible();
    await expect(page.getByRole('group', { name: 'Day' })).toHaveCount(0);
  });

  test('sets up a weekly newsletter that persists, then turns it off', async ({
    page,
  }) => {
    await page.getByRole('radio', { name: /^Weekly/ }).click();
    await page.getByRole('button', { name: 'Wed', exact: true }).click();

    await timeSelect(page).click();
    await page.getByRole('option', { name: '08:00', exact: true }).click();

    await page.getByRole('combobox', { name: /Timezone/ }).click();
    await page.getByPlaceholder('Search timezones…').fill('tokyo');
    await page.getByRole('option', { name: 'Asia/Tokyo', exact: true }).click();

    await expect(
      page.getByText('You have unsaved changes. Save to update your schedule.'),
    ).toBeVisible();
    await save(page);
    await expect(
      page.getByText(
        /^Next newsletter: Wednesday \d+ \w+, 08:00 \(Asia\/Tokyo\)$/,
      ),
    ).toBeVisible();

    await page.reload();
    await expect(page.getByRole('radio', { name: /^Weekly/ })).toBeChecked({
      timeout: 15_000,
    });
    await expect(
      page.getByRole('button', { name: 'Wed', exact: true }),
    ).toHaveAttribute('aria-pressed', 'true');
    await expect(timeSelect(page)).toHaveText(/08:00/);
    await expect(page.getByRole('combobox', { name: /Timezone/ })).toHaveText(
      /Asia\/Tokyo/,
    );

    await page.getByRole('radio', { name: /^Off/ }).click();
    await save(page);
    await expect(page.getByText('Your newsletter is off.')).toBeVisible();

    await page.reload();
    await expect(page.getByRole('radio', { name: /^Off/ })).toBeChecked({
      timeout: 15_000,
    });
  });

  test('shows the day only for weekly', async ({ page }) => {
    await page.getByRole('radio', { name: /^Daily/ }).click();
    await expect(page.getByRole('group', { name: 'Day' })).toHaveCount(0);
    await expect(timeSelect(page)).toBeVisible();

    await page.getByRole('radio', { name: /^Weekly/ }).click();
    await expect(page.getByRole('group', { name: 'Day' })).toBeVisible();

    await page.getByRole('button', { name: 'Discard' }).click();
    await expect(page.getByRole('radio', { name: /^Off/ })).toBeChecked();
  });
});
