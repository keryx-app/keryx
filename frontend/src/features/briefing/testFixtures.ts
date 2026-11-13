import type { BriefingItemOut, BriefingOut } from '@/api/openapi'

/** Builders for briefing specs. Test-only: nothing in the app imports this. */
export const makeBriefingItem = (
  overrides: Partial<BriefingItemOut> = {},
): BriefingItemOut => ({
  candidate_id: 'story-1',
  tier: 'lead',
  position: 1,
  headline: 'Election called for March',
  summary: 'The prime minister called an early vote.',
  summary_pending: false,
  tags: [{ id: 'tag-politics', title: 'Politics' }],
  regions: [{ id: 'region-fr', name: 'France' }],
  is_new: true,
  why: 'Matched: Politics (Priority).',
  matched: { tags: ['Politics'], regions: [], entities: [] },
  publishers: ['BBC', 'Reuters'],
  publisher_count: 2,
  articles: [
    {
      id: 'entry-1',
      title: 'Election called',
      url: 'https://example.com/entry-1',
      date: '2026-11-13T08:00:00Z',
      publisher: 'BBC',
      is_paywalled: false,
    },
    {
      id: 'entry-2',
      title: 'Snap vote in March',
      url: 'https://example.com/entry-2',
      date: '2026-11-13T07:00:00Z',
      publisher: 'Reuters',
      is_paywalled: false,
    },
  ],
  new_article_count: null,
  is_paywalled: false,
  bookmarked: false,
  representative_entry_id: 'entry-1',
  ...overrides,
})

export const makeBriefing = (
  overrides: Partial<BriefingOut> = {},
): BriefingOut => ({
  id: 'briefing-1',
  window_start: '2026-11-12T18:20:00Z',
  window_end: '2026-11-13T09:00:00Z',
  opened_at: null,
  new_count: 0,
  remaining_count: 31,
  items: [makeBriefingItem()],
  ...overrides,
})
