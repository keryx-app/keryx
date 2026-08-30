import type { InfiniteData } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import type { PaginatedNewsOut } from '@/api/openapi'

import { patchVoteInNewsCache } from './utils'

const entry = (id: string, vote: 'upvote' | 'downvote' | null = null) => ({
  id,
  title: `Story ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-08-01T00:00:00Z',
  external_id: null,
  news_source: { id: 's1', name: 'Reuters' },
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

    expect(result.pages[1].items[0].vote).toBe('upvote')
  })

  it('leaves other entries and pagination untouched', () => {
    const result = patchVoteInNewsCache(data(), 'c', 'upvote')

    expect(result.pages[0].items.map((i) => i.vote)).toEqual([null, null])
    expect(result.pages[1].items[1].vote).toBeNull()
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

    expect(input.pages[0].items[0].vote).toBeNull()
  })

  it('can clear a vote back to null', () => {
    const withVote = patchVoteInNewsCache(data(), 'a', 'upvote')

    const cleared = patchVoteInNewsCache(withVote, 'a', null)

    expect(cleared.pages[0].items[0].vote).toBeNull()
  })
})
