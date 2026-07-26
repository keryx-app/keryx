import { test, expect } from '@playwright/test';

test('frontend loads through Traefik', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Welcome to TanStack Start' })).toBeVisible();
});

test('api is reachable through Traefik', async ({ request }) => {
  const response = await request.get('/api/health');
  expect(response.ok()).toBeTruthy();
});
