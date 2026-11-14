import { test, expect, type Page } from '@playwright/test';

const SEEDED_EMAIL = 'test@keryx.news';
const SEEDED_PASSWORD = '123456';

const login = async (page: Page) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(SEEDED_EMAIL);
  await page.getByLabel('Password').fill(SEEDED_PASSWORD);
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

test.describe('news', () => {
  test('redirects an unauthenticated user to login with a next param', async ({
    page,
  }) => {
    await page.goto('/news');

    await expect(page).toHaveURL(/\/auth\/login\?next=%2Fnews$/);
  });

  test('does not show the account menu trigger when signed out', async ({
    page,
  }) => {
    await page.goto('/');

    await expect(
      page.getByRole('button', { name: 'Account' }),
    ).not.toBeVisible();
  });

  test('shows the My Feed item and navigates to /news', async ({ page }) => {
    await login(page);

    await page.getByRole('button', { name: 'Account' }).click();
    await page.getByRole('menuitem', { name: 'My Feed' }).click();

    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
  });

  test('lets a signed-in user load /news directly', async ({ page }) => {
    await login(page);

    await page.goto('/news');

    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
    // The Briefing is the landing tab; the feed only loads once All news opens.
    await page.getByRole('tab', { name: 'All news' }).click();
    await expect(page.getByText('Failed to load news.')).not.toBeVisible();
  });

  test('redirects a signed-in user from the homepage to their feed', async ({
    page,
  }) => {
    await login(page);

    await page.goto('/');

    // See setTopicPreference in news-topics.spec.ts for why this needs a
    // longer-than-default timeout under parallel-worker CPU contention.
    await expect(page).toHaveURL(/\/news$/, { timeout: 15_000 });
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('shows the marketing homepage to a signed-out visitor', async ({
    page,
  }) => {
    await page.goto('/');

    await expect(page).toHaveURL(/\/$/);
    await expect(
      page.getByRole('heading', {
        name: 'The news that matters to you, all in one feed.',
      }),
    ).toBeVisible();
  });
});
