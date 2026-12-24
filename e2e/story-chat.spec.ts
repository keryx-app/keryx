import { test, expect, type Page, type TestInfo } from '@playwright/test';

// Story chat (KER-308) on "Seeded Politics story" (see story-page.spec.ts
// for how it's seeded and found). The e2e stack runs with
// ENABLE_TEST_ENDPOINTS=true, so the chat streams the backend's canned answer
// (CANNED_ANSWER in backend/api/domains/chat/service/story_chat.py) citing
// the story's first article, without calling Claude. Each browser logs in as
// its own fixture account (backend/scripts/seed_user.py), since every
// answer counts against that reader's daily questions.
const TEST_PASSWORD = 'super-secret-1';
const STORY_TITLE = 'Seeded Politics story';

const emailFor = (testInfo: TestInfo) =>
  `e2e-story-chat-${testInfo.project.name}@keryx.news`;

const login = async (page: Page, email: string) => {
  await page.goto('/auth/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(TEST_PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/news$/, { timeout: 30_000 });
  await expect(page.getByRole('heading', { name: 'News' })).toBeVisible({
    timeout: 15_000,
  });
};

const seededStoryId = async (page: Page): Promise<string> => {
  const response = await page.request.get('/api/top-stories?period=week');
  if (!response.ok()) {
    throw new Error(`GET /api/top-stories failed: ${response.status()}`);
  }
  const { items } = (await response.json()) as {
    items: { story_id: string; title: string }[];
  };
  const story = items.find((item) => item.title === STORY_TITLE);
  if (!story) throw new Error(`"${STORY_TITLE}" is not in Past week`);
  return story.story_id;
};

test.describe.configure({ mode: 'serial' });

test.describe('story chat', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    await login(page, emailFor(testInfo));
  });

  test('asks a starter and shows the cited answer', async ({ page }) => {
    await page.goto(`/stories/${await seededStoryId(page)}`);
    await expect(
      page.getByRole('heading', { level: 1, name: STORY_TITLE }),
    ).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: 'Ask about this story' }).click();
    // Docked beside the story on desktop-sized windows.
    const chat = page.getByRole('complementary', {
      name: 'Ask about this story',
    });
    await chat
      .getByRole('button', { name: 'What changed most recently?' })
      .click();

    const answer = chat.getByRole('article', { name: 'Answer' });
    await expect(answer).toContainText(
      'This is a canned test answer about the story',
      { timeout: 15_000 },
    );
    const chip = answer.getByRole('link', { name: /^Source 1: / });
    await expect(chip).toHaveText('1');
    await expect(chip).toHaveAttribute('target', '_blank');
    await expect(answer.getByRole('list', { name: 'Sources' })).toContainText(
      /^1 /,
    );
    await expect(answer).toContainText('Background ·');
    await expect(chat.getByText('What changed most recently?')).toBeVisible();

    await chat.getByRole('button', { name: 'Close chat' }).click();
    await expect(chat).toBeHidden();
  });

  test('opens as a bottom sheet on a phone', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/stories/${await seededStoryId(page)}`);

    await page
      .getByRole('button', { name: 'Ask about this story' })
      .click({ timeout: 15_000 });

    const sheet = page.getByRole('dialog', { name: 'Ask about this story' });
    await expect(sheet).toBeVisible();
    await sheet.getByRole('textbox', { name: 'Your question' }).fill('Why?');
    await sheet.getByRole('button', { name: 'Send' }).click();
    await expect(
      sheet.getByRole('article', { name: 'Answer' }).getByRole('link', {
        name: /^Source 1: /,
      }),
    ).toBeVisible({ timeout: 15_000 });
  });

  test('a long chat scrolls inside the bottom sheet', async ({ page }) => {
    // KER-309: the sheet used to grow with the conversation, off the top of
    // the screen, so the log never overflowed and couldn't be scrolled.
    const viewport = { width: 390, height: 844 };
    await page.setViewportSize(viewport);
    await page.goto(`/stories/${await seededStoryId(page)}`);

    await page
      .getByRole('button', { name: 'Ask about this story' })
      .click({ timeout: 15_000 });
    const sheet = page.getByRole('dialog', { name: 'Ask about this story' });
    const answers = sheet.getByRole('article', { name: 'Answer' });

    for (let asked = 1; asked <= 4; asked++) {
      await sheet
        .getByRole('textbox', { name: 'Your question' })
        .fill(`Question ${asked}?`);
      await sheet.getByRole('button', { name: 'Send' }).click();
      await expect(answers.nth(asked - 1)).toContainText(
        'This is a canned test answer',
        { timeout: 15_000 },
      );
    }

    const box = await sheet.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.y).toBeGreaterThanOrEqual(0);
    expect(box!.height).toBeLessThanOrEqual(viewport.height);

    const log = sheet.getByRole('log', { name: 'Conversation' });
    const first = sheet.getByText('Question 1?');
    await expect(first).not.toBeInViewport();
    await log.evaluate((el) => el.scrollTo({ top: 0 }));
    await expect(first).toBeInViewport();
  });
});
