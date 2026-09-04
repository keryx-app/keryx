import { randomUUID } from 'node:crypto';

import { test, expect, type Page } from '@playwright/test';

// Each test registers its own user (it mutates that user's onboarding flag and
// tag preferences), so it runs safely alongside the chromium/firefox/webkit
// projects `just e2e` launches in parallel -- same rationale as
// news-topics.spec.ts.
const TEST_PASSWORD = 'super-secret-1';

const register = async (page: Page, email: string) => {
  await page.goto('/auth/signup');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(
    page.getByText('Account created. You can now log in.'),
  ).toBeVisible();
};

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
};

test.describe('topic onboarding', () => {
  test('a new user is sent to onboarding on first login and can skip', async ({
    page,
  }) => {
    const email = `e2e-onboarding-skip-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);

    await expect(page).toHaveURL(/\/onboarding\/topics$/);
    await expect(
      page.getByRole('heading', { name: 'Choose your topics' }),
    ).toBeVisible();

    await page.getByRole('button', { name: 'Skip for now' }).click();
    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();

    // Onboarding does not reappear on a later visit.
    await page.goto('/news');
    await expect(page).toHaveURL(/\/news$/);
    await expect(page.getByRole('heading', { name: 'News' })).toBeVisible();
  });

  test('a preference set during onboarding persists to the feed', async ({
    page,
  }) => {
    const email = `e2e-onboarding-save-${randomUUID()}@example.com`;
    await register(page, email);
    await login(page, email);
    await expect(page).toHaveURL(/\/onboarding\/topics$/);

    const football = page.getByRole('radiogroup', { name: 'Football' });
    await football.getByRole('radio', { name: 'Football: Muted' }).click();
    await page.getByRole('button', { name: 'Save & continue' }).click();

    await expect(page).toHaveURL(/\/news$/);

    // Reopen through the modal and confirm the choice stuck.
    await page.getByRole('button', { name: 'Topics', exact: true }).click();
    await expect(
      page
        .getByRole('radiogroup', { name: 'Football' })
        .getByRole('radio', { name: 'Football: Muted' }),
    ).toBeChecked();
  });
});
