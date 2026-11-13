import type { InfiniteData } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import type {
  BriefingOut,
  NewsEntryFeedItemOut,
  PaginatedNewsOut,
} from '@/api/openapi'

import {
  addEntryToBookmarksCache,
  patchBookmarkInBriefing,
  patchBookmarkInNewsCache,
  removeEntryFromBookmarksCache,
} from './bookmarkCache'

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

const bookmarks = (
  pages: string[][],
  total: number,
): InfiniteData<PaginatedNewsOut> => ({
  pageParams: pages.map((_, index) => index * 2),
  pages: pages.map((ids, index) => ({
    items: ids.map((id) => entry(id, true)),
    pagination: { total, limit: 2, offset: index * 2 },
  })),
})

const ids = (cache: InfiniteData<PaginatedNewsOut>) =>
  cache.pages.map((page) => page.items.map((item) => item.id))

const totals = (cache: InfiniteData<PaginatedNewsOut>) =>
  cache.pages.map((page) => page.pagination.total)

describe('removeEntryFromBookmarksCache', () => {
  it('drops the entry from whichever page holds it', () => {
    const result = removeEntryFromBookmarksCache(
      bookmarks([['a', 'b'], ['c']], 3),
      'b',
    )

    expect(ids(result)).toEqual([['a'], ['c']])
  })

  it('lowers the total on every page by one', () => {
    const result = removeEntryFromBookmarksCache(
      bookmarks([['a', 'b'], ['c']], 3),
      'b',
    )

    expect(totals(result)).toEqual([2, 2])
  })

  it('still lowers the total when the entry is on a page not loaded yet', () => {
    // Unbookmarked from Recent news while the Bookmarked tab has only
    // fetched its first page: the server count still drops by one.
    const result = removeEntryFromBookmarksCache(
      bookmarks([['a', 'b']], 5),
      'z',
    )

    expect(ids(result)).toEqual([['a', 'b']])
    expect(totals(result)).toEqual([4])
  })

  it('never takes the total below zero', () => {
    const result = removeEntryFromBookmarksCache(bookmarks([[]], 0), 'a')

    expect(totals(result)).toEqual([0])
  })

  it('does not mutate the input', () => {
    const input = bookmarks([['a', 'b']], 2)

    removeEntryFromBookmarksCache(input, 'a')

    expect(ids(input)).toEqual([['a', 'b']])
    expect(totals(input)).toEqual([2])
  })
})

describe('addEntryToBookmarksCache', () => {
  it('returns the data unchanged when the entry is already in a page', () => {
    const input = bookmarks([['a', 'b'], ['c']], 3)
    const result = addEntryToBookmarksCache(input, entry('b'))

    expect(result).toBe(input)
  })

  it('appends the entry, marked bookmarked, to the last page when every bookmark is loaded', () => {
    const result = addEntryToBookmarksCache(
      bookmarks([['a', 'b'], ['c']], 3),
      entry('n', false),
    )

    expect(ids(result)).toEqual([
      ['a', 'b'],
      ['c', 'n'],
    ])
    const added = asEntry(result.pages[1].items[1])
    expect(added.bookmarked).toBe(true)
    expect(added.type).toBe('entry')
  })

  it('appends into an empty list', () => {
    const result = addEntryToBookmarksCache(
      bookmarks([[]], 0),
      entry('n', false),
    )

    expect(ids(result)).toEqual([['n']])
    expect(totals(result)).toEqual([1])
  })

  it('raises the total on every page by one', () => {
    const result = addEntryToBookmarksCache(
      bookmarks([['a', 'b'], ['c']], 3),
      entry('n'),
    )

    expect(totals(result)).toEqual([4, 4])
  })

  it('only raises the total when later pages are still unloaded', () => {
    // Oldest-first order puts the new bookmark at the very end, which
    // infinite scroll will fetch once the reader reaches it -- appending
    // it now would place it ahead of entries it should follow.
    const result = addEntryToBookmarksCache(
      bookmarks([['a', 'b']], 5),
      entry('n'),
    )

    expect(ids(result)).toEqual([['a', 'b']])
    expect(totals(result)).toEqual([6])
  })

  it('does not mutate the input', () => {
    const input = bookmarks([['a']], 1)

    addEntryToBookmarksCache(input, entry('n'))

    expect(ids(input)).toEqual([['a']])
    expect(totals(input)).toEqual([1])
  })
})

describe('patchBookmarkInBriefing', () => {
  const briefing = {
    id: 'b1',
    window_start: '2026-11-12T18:20:00Z',
    window_end: '2026-11-13T09:00:00Z',
    opened_at: null,
    new_count: 0,
    remaining_count: 0,
    items: [
      { representative_entry_id: 'e1', bookmarked: false },
      { representative_entry_id: 'e2', bookmarked: false },
    ],
  } as unknown as BriefingOut

  it('sets bookmarked on the item whose representative entry matches', () => {
    const next = patchBookmarkInBriefing(briefing, 'e2', true)

    expect(next.items.map((item) => item.bookmarked)).toEqual([false, true])
  })

  it('does not mutate the input', () => {
    patchBookmarkInBriefing(briefing, 'e1', true)

    expect(briefing.items[0].bookmarked).toBe(false)
  })
})
