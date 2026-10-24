import type { InfiniteData } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import type {
  NewsEntryFeedItemOut,
  NewsGroupOut,
  PaginatedNewsOut,
} from '@/api/openapi'

import { patchVoteInNewsCache } from './utils'

// Test data below is always a standalone entry unless a case says otherwise,
// so assertions can narrow past the entry/group union without a runtime check.
const asEntry = (item: PaginatedNewsOut['items'][number]) =>
  item as NewsEntryFeedItemOut

const entry = (id: string, vote: 'upvote' | 'downvote' | null = null) => ({
  id,
  type: 'entry' as const,
  title: `Story ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-08-01T00:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  vote,
})

const data = (): InfiniteData<PaginatedNewsOut> => ({
  pageParams: [0, 2],
  pages: [
    {
      items: [entry('a'), entry('b')],
      pagination: { total: 4, limit: 2, offset: 0 },
    },
    {
      items: [entry('c'), entry('d')],
      pagination: { total: 4, limit: 2, offset: 2 },
    },
  ],
})

describe('patchVoteInNewsCache', () => {
  it('sets the vote on the matching entry across pages', () => {
    const result = patchVoteInNewsCache(data(), 'c', 'upvote')

    expect(asEntry(result.pages[1].items[0]).vote).toBe('upvote')
  })

  it('leaves other entries and pagination untouched', () => {
    const result = patchVoteInNewsCache(data(), 'c', 'upvote')

    expect(result.pages[0].items.map((i) => asEntry(i).vote)).toEqual([
      null,
      null,
    ])
    expect(asEntry(result.pages[1].items[1]).vote).toBeNull()
    expect(result.pages[1].pagination).toEqual({
      total: 4,
      limit: 2,
      offset: 2,
    })
    expect(result.pageParams).toEqual([0, 2])
  })

  it('does not mutate the input', () => {
    const input = data()

    patchVoteInNewsCache(input, 'a', 'downvote')

    expect(asEntry(input.pages[0].items[0]).vote).toBeNull()
  })

  it('can clear a vote back to null', () => {
    const withVote = patchVoteInNewsCache(data(), 'a', 'upvote')

    const cleared = patchVoteInNewsCache(withVote, 'a', null)

    expect(asEntry(cleared.pages[0].items[0]).vote).toBeNull()
  })

  it('sets the vote on a matching entry nested inside a group', () => {
    const groupData = {
      pageParams: [0],
      pages: [
        {
          items: [
            {
              id: 'g1',
              type: 'group' as const,
              title: 'Grouped story',
              entries: [entry('m1'), entry('m2')],
            },
          ],
          pagination: { total: 1, limit: 10, offset: 0 },
        },
      ],
    } as unknown as InfiniteData<PaginatedNewsOut>

    const result = patchVoteInNewsCache(groupData, 'm2', 'downvote')
    const group = result.pages[0].items[0] as unknown as NewsGroupOut

    expect(group.entries.map((e) => e.vote)).toEqual([null, 'downvote'])
  })

  it('leaves a group item untouched, matching no vote id against its own', () => {
    const withGroup: InfiniteData<PaginatedNewsOut> = {
      pageParams: [0],
      pages: [
        {
          items: [
            {
              id: 'g1',
              type: 'group',
              title: 'Grouped story',
              tag: {
                id: 't1',
                title: 'World',
                category: { id: 'c1', name: 'World' },
              },
              entries: [entry('a')],
            },
          ],
          pagination: { total: 1, limit: 10, offset: 0 },
        },
      ],
    }

    const result = patchVoteInNewsCache(withGroup, 'g1', 'upvote')

    expect(result.pages[0].items[0]).toEqual(withGroup.pages[0].items[0])
  })
})
