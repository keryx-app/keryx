import type { InfiniteData } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import type { NewsEntryFeedItemOut, PaginatedNewsOut } from '@/api/openapi'

import { patchBookmarkInNewsCache } from './utils'

const asEntry = (item: PaginatedNewsOut['items'][number]) =>
  item as NewsEntryFeedItemOut

const entry = (id: string, bookmarked = false) => ({
  id,
  type: 'entry' as const,
  title: `Story ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-08-01T00:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  bookmarked,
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

describe('patchBookmarkInNewsCache', () => {
  it('sets bookmarked on the matching standalone entry across pages', () => {
    const result = patchBookmarkInNewsCache(data(), 'c', true)

    expect(asEntry(result.pages[1].items[0]).bookmarked).toBe(true)
  })

  it('leaves other entries and pagination untouched', () => {
    const result = patchBookmarkInNewsCache(data(), 'c', true)

    expect(result.pages[0].items.map((i) => asEntry(i).bookmarked)).toEqual([
      false,
      false,
    ])
    expect(asEntry(result.pages[1].items[1]).bookmarked).toBe(false)
    expect(result.pages[1].pagination).toEqual({
      total: 4,
      limit: 2,
      offset: 2,
    })
    expect(result.pageParams).toEqual([0, 2])
  })

  it('does not mutate the input', () => {
    const input = data()

    patchBookmarkInNewsCache(input, 'a', true)

    expect(asEntry(input.pages[0].items[0]).bookmarked).toBe(false)
  })

  it('can clear bookmarked back to false', () => {
    const withBookmark = patchBookmarkInNewsCache(data(), 'a', true)

    const cleared = patchBookmarkInNewsCache(withBookmark, 'a', false)

    expect(asEntry(cleared.pages[0].items[0]).bookmarked).toBe(false)
  })

  it('sets bookmarked on a matching entry nested inside a group', () => {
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
              entries: [entry('a'), entry('b')],
            },
          ],
          pagination: { total: 1, limit: 10, offset: 0 },
        },
      ],
    }

    const result = patchBookmarkInNewsCache(withGroup, 'b', true)

    const [group] = result.pages[0].items
    if (group.type !== 'group') throw new Error('expected a group item')
    expect(group.entries.map((e) => e.bookmarked)).toEqual([false, true])
  })

  it('leaves a group item untouched, matching no id against its own', () => {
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

    const result = patchBookmarkInNewsCache(withGroup, 'g1', true)

    const [group] = result.pages[0].items
    if (group.type !== 'group') throw new Error('expected a group item')
    expect(group.entries[0].bookmarked).toBe(false)
  })
})
