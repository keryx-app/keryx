import type { TopStoriesOut, TopStoryItemOut } from '@/api/openapi'

/** Builders for Top stories specs. Test-only: nothing in the app imports
 * this. */
export const makeTopStoryItem = (
  overrides: Partial<TopStoryItemOut> = {},
): TopStoryItemOut => ({
  candidate_id: 'story-1',
  story_id: 'story-1',
  rank: 1,
  title: 'Verstappen wins in Las Vegas',
  tldr: null,
  headline: 'Verstappen takes the title in Las Vegas',
  summary: 'The Dutch driver sealed his fifth championship.',
  first_seen_at: '2026-11-21T08:00:00Z',
  last_updated_at: '2026-11-22T09:00:00Z',
  tags: [{ id: 'tag-motorsport', title: 'Motorsport' }],
  regions: [{ id: 'region-us', name: 'United States' }],
  matched: { tags: ['Motorsport'], regions: [], entities: [] },
  publishers: ['BBC', 'Reuters'],
  publisher_count: 12,
  bookmarked: false,
  is_breaking: false,
  is_paywalled: false,
  representative_entry_id: 'entry-1',
  articles: [
    {
      id: 'entry-1',
      title: 'Verstappen champion again',
      url: 'https://example.com/entry-1',
      date: '2026-11-22T09:00:00Z',
      publisher: 'BBC',
      is_paywalled: false,
    },
    {
      id: 'entry-2',
      title: 'Fifth title for Verstappen',
      url: 'https://example.com/entry-2',
      date: '2026-11-22T08:00:00Z',
      publisher: 'Reuters',
      is_paywalled: true,
    },
  ],
  update_count: 1,
  period_updates: [
    {
      id: 'story-1',
      headline: 'Verstappen takes the title in Las Vegas',
      summary: 'The Dutch driver sealed his fifth championship.',
      date: '2026-11-21T08:00:00Z',
      publisher_count: 12,
    },
  ],
  earlier_updates: [],
  ...overrides,
})

export const makeTopStories = (
  overrides: Partial<TopStoriesOut> = {},
): TopStoriesOut => ({
  period: 'day',
  window_start: '2026-11-21T14:05:00Z',
  window_end: '2026-11-22T14:05:00Z',
  items: [makeTopStoryItem()],
  ...overrides,
})
