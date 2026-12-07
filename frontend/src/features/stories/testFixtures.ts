import type {
  StoryPageArticleOut,
  StoryPageOut,
  StoryPageUpdateOut,
} from '@/api/openapi'

/** Builders for story page specs. Test-only: nothing in the app imports
 * this. */
export const makeArticle = (
  overrides: Partial<StoryPageArticleOut> = {},
): StoryPageArticleOut => ({
  id: 'article-1',
  title: 'Lisbon transit strike ends after 9% pay deal',
  url: 'https://example.com/article-1',
  date: '2026-11-28T09:15:00Z',
  publisher: 'Reuters',
  is_paywalled: false,
  bookmarked: false,
  ...overrides,
})

export const makeUpdate = (
  overrides: Partial<StoryPageUpdateOut> = {},
): StoryPageUpdateOut => ({
  id: 'update-1',
  headline: 'Unions accept 9% deal and end the Lisbon transit strike',
  summary: 'Services restart on Monday.',
  summary_pending: false,
  first_entry_at: '2026-11-28T09:15:00Z',
  latest_entry_at: '2026-11-28T09:15:00Z',
  articles: [makeArticle()],
  is_breaking: false,
  ...overrides,
})

export const makeStory = (
  overrides: Partial<StoryPageOut> = {},
): StoryPageOut => ({
  id: 'story-1',
  title: 'Lisbon transit strike',
  tldr: null,
  update_count: 2,
  publisher_count: 3,
  latest_entry_at: '2026-11-28T09:15:00Z',
  tags: [{ id: 'politics', name: 'Politics' }],
  regions: [{ id: 'portugal', name: 'Portugal' }],
  bookmarked: false,
  updates: [
    makeUpdate({
      id: 'update-0',
      headline: 'Lisbon metro and bus workers announce a strike',
      summary: 'Unions called an indefinite walkout.',
      first_entry_at: '2026-11-22T09:10:00Z',
      latest_entry_at: '2026-11-22T12:00:00Z',
      articles: [makeArticle({ id: 'article-0', title: 'Strike called' })],
    }),
    makeUpdate(),
  ],
  ...overrides,
})
