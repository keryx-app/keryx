import { test, expect, type Page } from '@playwright/test';

const NON_SUPERUSER_EMAIL = 'test@keryx.news';
const NON_SUPERUSER_PASSWORD = '123456';
const SUPERUSER_EMAIL = 'admin@keryx.news';
const SUPERUSER_PASSWORD = '123456';

const login = async (page: Page, email: string, password: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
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

test.describe('admin access control', () => {
  test('redirects an unauthenticated user to login with a next param', async ({
    page,
  }) => {
    await page.goto('/admin/tags');

    await expect(page).toHaveURL(/\/auth\/login\?next=%2Fadmin%2Ftags$/);
  });

  test('redirects a signed-in non-superuser away from /admin/tags', async ({
    page,
  }) => {
    await login(page, NON_SUPERUSER_EMAIL, NON_SUPERUSER_PASSWORD);

    await page.goto('/admin/tags');

    await expect(page).toHaveURL(/\/news$/);
    await expect(
      page.getByRole('heading', { name: 'Admin' }),
    ).not.toBeVisible();
  });

  test('redirects a signed-in non-superuser away from /admin/sources', async ({
    page,
  }) => {
    await login(page, NON_SUPERUSER_EMAIL, NON_SUPERUSER_PASSWORD);

    await page.goto('/admin/sources');

    await expect(page).toHaveURL(/\/news$/);
  });

  test('does not show the Admin Panel item in the menu for a non-superuser', async ({
    page,
  }) => {
    await login(page, NON_SUPERUSER_EMAIL, NON_SUPERUSER_PASSWORD);

    await page.getByRole('button', { name: 'Account' }).click();

    await expect(
      page.getByRole('menuitem', { name: 'Admin Panel' }),
    ).not.toBeVisible();
  });

  test('shows the Admin Panel item for a superuser and navigates to /admin/tags', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);

    await page.getByRole('button', { name: 'Account' }).click();
    await page.getByRole('menuitem', { name: 'Admin Panel' }).click();

    await expect(page).toHaveURL(/\/admin\/tags$/);
    await expect(
      page.getByRole('heading', { name: 'Tagging health' }),
    ).toBeVisible();
  });

  test('redirects bare /admin to /admin/tags for a superuser', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);

    await page.goto('/admin');

    await expect(page).toHaveURL(/\/admin\/tags$/);
  });
});

test.describe('admin dashboard', () => {
  test('lets a superuser load /admin/tags directly', async ({ page }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);

    await page.goto('/admin/tags');

    await expect(page.getByRole('heading', { name: 'Admin' })).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Tagging health' }),
    ).toBeVisible();
    await expect(page.getByText('Failed to load')).toHaveCount(0);
  });

  test('lets a superuser load /admin/sources directly and see the seeded sources', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);

    await page.goto('/admin/sources');

    await expect(
      page.getByRole('heading', { name: 'News sources' }),
    ).toBeVisible();
    await expect(page.getByText('Failed to load')).toHaveCount(0);
    await expect(page.getByText('BBC News - World')).toBeVisible();
  });

  test('switches between tabs via the nav links', async ({ page }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);
    await page.goto('/admin/tags');

    await page.getByRole('link', { name: 'News sources' }).click();

    await expect(page).toHaveURL(/\/admin\/sources$/);
    await expect(
      page.getByRole('heading', { name: 'News sources' }),
    ).toBeVisible();
  });

  test('filters tagging health by a date range', async ({ page }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);
    await page.goto('/admin/tags');
    await expect(
      page.getByRole('heading', { name: 'Tagging health' }),
    ).toBeVisible();

    await page.getByLabel('Start date').fill('2020-01-01');
    await page.getByLabel('End date').fill('2020-01-31');

    await expect(
      page.getByText('Showing 2020-01-01 to 2020-01-31'),
    ).toBeVisible();
  });

  test('sorts the tagging health table by count when the Count header is clicked', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);
    await page.goto('/admin/tags');
    await expect(
      page.getByRole('heading', { name: 'Tagging health' }),
    ).toBeVisible();

    const countHeader = page.getByRole('columnheader', { name: 'Count' });
    await expect(countHeader).toHaveAttribute('aria-sort', 'none');

    await countHeader.getByRole('button').click();
    await expect(countHeader).toHaveAttribute('aria-sort', 'ascending');

    await countHeader.getByRole('button').click();
    await expect(countHeader).toHaveAttribute('aria-sort', 'descending');
  });

  test('sorts the news sources table by total ingested when the header is clicked', async ({
    page,
  }) => {
    await login(page, SUPERUSER_EMAIL, SUPERUSER_PASSWORD);
    await page.goto('/admin/sources');
    await expect(
      page.getByRole('heading', { name: 'News sources' }),
    ).toBeVisible();

    const totalIngestedHeader = page.getByRole('columnheader', {
      name: 'Total ingested',
    });
    await expect(totalIngestedHeader).toHaveAttribute('aria-sort', 'none');

    await totalIngestedHeader.getByRole('button').click();
    await expect(totalIngestedHeader).toHaveAttribute(
      'aria-sort',
      'ascending',
    );

    await totalIngestedHeader.getByRole('button').click();
    await expect(totalIngestedHeader).toHaveAttribute(
      'aria-sort',
      'descending',
    );
  });
});
