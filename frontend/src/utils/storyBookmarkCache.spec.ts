import type { InfiniteData } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import type {
  PaginatedSavedStoriesOut,
  SavedStoryOut,
  TopStoriesOut,
  TopStoryItemOut,
} from '@/api/openapi'

import {
  countStoryInSavedStories,
  patchTopStoriesBookmark,
  removeStoryFromSavedStories,
} from './storyBookmarkCache'

const saved = (id: string): SavedStoryOut => ({
  id,
  title: `Story ${id}`,
  latest_headline: `Headline ${id}`,
  update_count: 1,
  latest_entry_at: '2026-11-28T09:00:00Z',
  saved_at: '2026-11-28T10:00:00Z',
  has_new_update: false,
})

const savedPages = (
  ...pages: string[][]
): InfiniteData<PaginatedSavedStoriesOut> => {
  const total = pages.flat().length
  return {
    pageParams: pages.map((_, i) => i * 10),
    pages: pages.map((ids, i) => ({
      items: ids.map(saved),
      pagination: { total, limit: 10, offset: i * 10 },
    })),
  }
}

const topStories = (...storyIds: string[]): TopStoriesOut => ({
  period: 'day',
  window_start: '2026-11-28T00:00:00Z',
  window_end: '2026-11-29T00:00:00Z',
  items: storyIds.map(
    (story_id) => ({ story_id, bookmarked: false }) as TopStoryItemOut,
  ),
})

describe('patchTopStoriesBookmark', () => {
  it('flags only the matching story', () => {
    const result = patchTopStoriesBookmark(topStories('a', 'b'), 'b', true)

    expect(result.items.map((i) => [i.story_id, i.bookmarked])).toEqual([
      ['a', false],
      ['b', true],
    ])
  })
})

describe('removeStoryFromSavedStories', () => {
  it('drops the story from every page and lowers each total', () => {
    const result = removeStoryFromSavedStories(
      savedPages(['a', 'b'], ['c']),
      'b',
    )

    expect(result.pages.map((p) => p.items.map((i) => i.id))).toEqual([
      ['a'],
      ['c'],
    ])
    expect(result.pages.map((p) => p.pagination.total)).toEqual([2, 2])
  })

  it('still lowers the total for a story not loaded yet', () => {
    const result = removeStoryFromSavedStories(savedPages(['a']), 'zz')

    expect(result.pages[0].pagination.total).toBe(0)
  })
})

describe('countStoryInSavedStories', () => {
  it('raises each total without adding a row', () => {
    const result = countStoryInSavedStories(savedPages(['a']), 'new')

    expect(result.pages[0].items.map((i) => i.id)).toEqual(['a'])
    expect(result.pages[0].pagination.total).toBe(2)
  })

  it('leaves the list alone when the story is already in it', () => {
    const data = savedPages(['a'])

    expect(countStoryInSavedStories(data, 'a')).toBe(data)
  })
})
