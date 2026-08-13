import { test, expect, type Page } from '@playwright/test';

const SEEDED_EMAIL = 'admin@keryx.news';
const SEEDED_PASSWORD = '123456';

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(SEEDED_EMAIL);
  await page.getByLabel('Password').fill(SEEDED_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/$/);
};

// Opens the topics dialog and toggles exactly the given tags (each flips
// from whatever state it was left in by a previous test), then saves.
// Every test that calls this is responsible for calling it again at the end
// to toggle its own tags back off, so the suite leaves the seeded fixture
// user's selection empty for the next test/run -- same convention as
// 'saving persists the change and it survives a reload' below.
const toggleAndSaveTopics = async (page: Page, tagNames: string[]) => {
  await page.getByRole('button', { name: 'Topics' }).click();
  await expect(page.getByRole('switch').first()).toBeVisible();

  for (const name of tagNames) {
    await page.getByRole('switch', { name }).click();
  }

  await page.getByRole('button', { name: 'Save' }).click();
  await expect(
    page.getByRole('heading', { name: 'Your topics' }),
  ).not.toBeVisible();
};

test.describe.configure({ mode: 'serial' });

test.describe('news topics', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/news');
  });

  test('shows a Topics button above the news table', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Topics' })).toBeVisible();
  });

  test('opens a dialog listing every topic grouped by category, none selected by default', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).toBeVisible();

    // Seeded categories, see backend/scripts/data/tags.json. Asserted by
    // name rather than count so this documents the grouping without
    // depending on exactly which/how many tags exist per category.
    await expect(page.getByRole('heading', { name: 'Sports' })).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Technology' }),
    ).toBeVisible();

    // The seeded admin user starts with no tag selections (see
    // backend/scripts/seed_user.py), so every switch starts unchecked.
    const switches = page.getByRole('switch');
    // The list populates asynchronously after the dialog opens; count()
    // doesn't wait/retry like expect() does, so wait for it to render first.
    await expect(switches.first()).toBeVisible();
    const total = await switches.count();
    expect(total).toBeGreaterThan(0);

    await expect(
      page.getByText(
        'Toggle a topic to add or remove it from your interests. 0 selected.',
      ),
    ).toBeVisible();
    await expect(switches.first()).not.toBeChecked();
    await expect(switches.last()).not.toBeChecked();
  });

  test('toggling a topic updates the selected count without saving', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics' }).click();

    const switches = page.getByRole('switch');
    await expect(switches.first()).toBeVisible();
    const target = switches.first();
    const targetName = await target.getAttribute('aria-label');

    await target.click();

    await expect(target).toBeChecked();
    await expect(
      page.getByText(
        'Toggle a topic to add or remove it from your interests. 1 selected.',
      ),
    ).toBeVisible();

    // Closing without saving must not persist the change.
    await page.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('button', { name: 'Topics' }).click();

    await expect(
      page.getByRole('switch', { name: targetName! }),
    ).not.toBeChecked();
  });

  test('saving persists the change and it survives a reload', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Topics' }).click();

    const switches = page.getByRole('switch');
    await expect(switches.first()).toBeVisible();
    const target = switches.first();
    const targetName = await target.getAttribute('aria-label');

    await target.click();
    await page.getByRole('button', { name: 'Save' }).click();

    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).not.toBeVisible();

    await page.reload();
    await page.getByRole('button', { name: 'Topics' }).click();

    await expect(
      page.getByText(
        'Toggle a topic to add or remove it from your interests. 1 selected.',
      ),
    ).toBeVisible();
    await expect(page.getByRole('switch', { name: targetName! })).toBeChecked();

    // Restore the seeded fixture's original (empty) selection.
    await page.getByRole('switch', { name: targetName! }).click();
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(
      page.getByRole('heading', { name: 'Your topics' }),
    ).not.toBeVisible();
  });

  // The following tests exercise the seeded news fixtures (see
  // backend/scripts/seed_news.py): 25 entries tagged Football and 4 tagged
  // Cricket. Football's count is deliberately above the frontend's page
  // size (10, see frontend/src/features/news/hooks/useUserNews.ts) so
  // selecting it alone spans multiple pages; Cricket's is deliberately below
  // it and disjoint from Football so switching between the two produces a
  // visibly different list.

  test('renders the seeded news for a selected topic', async ({ page }) => {
    await toggleAndSaveTopics(page, ['Football']);

    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);

    const firstItem = items.first();
    await expect(firstItem.getByText('Football update 1')).toBeVisible();
    await expect(
      firstItem.getByText('Football', { exact: true }),
    ).toBeVisible();
    await expect(firstItem.getByText('ESPN Football News')).toBeVisible();

    await toggleAndSaveTopics(page, ['Football']); // restore empty selection
  });

  test('loads further pages as the user scrolls (infinite scroll)', async ({
    page,
  }) => {
    // A small viewport keeps the 10 initially-loaded items taller than the
    // window, so the bottom sentinel starts off-screen and only enters view
    // -- triggering the next page -- once the test explicitly scrolls, the
    // same way a real user would.
    await page.setViewportSize({ width: 400, height: 500 });

    await toggleAndSaveTopics(page, ['Football']);

    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(items).toHaveCount(20);

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(items).toHaveCount(25); // all 25 seeded Football entries

    // Every seeded Football entry loaded, in newest-first order.
    await expect(page.getByText('Football update 25')).toBeVisible();

    await toggleAndSaveTopics(page, ['Football']); // restore empty selection
  });

  test('changing the selected topics changes the news shown', async ({
    page,
  }) => {
    await toggleAndSaveTopics(page, ['Football']);

    const items = page.getByRole('listitem');
    await expect(items).toHaveCount(10);
    await expect(page.getByText('Cricket update 1')).not.toBeVisible();

    // Swap the selection: Football off, Cricket on.
    await toggleAndSaveTopics(page, ['Football', 'Cricket']);

    await expect(items).toHaveCount(4); // all 4 seeded Cricket entries
    await expect(page.getByText('Cricket update 1')).toBeVisible();
    await expect(page.getByText('Football update 1')).not.toBeVisible();

    await toggleAndSaveTopics(page, ['Cricket']); // restore empty selection
  });
});
