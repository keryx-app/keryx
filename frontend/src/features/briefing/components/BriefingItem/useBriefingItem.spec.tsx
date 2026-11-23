import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { makeBriefingItem } from '../../testFixtures'
import { useBriefingItem } from './useBriefingItem'

vi.mock('@/api/readerEvents', () => ({
  sendEntryOpen: vi.fn(() => Promise.resolve()),
}))

describe('useBriefingItem', () => {
  it('derives the labels and links for an item', () => {
    const item = makeBriefingItem({ publisher_count: 4, new_article_count: 2 })

    const { result } = renderHook(() => useBriefingItem({ item }))

    expect(result.current.isExpandable).toBe(true)
    expect(result.current.sourcesLabel).toBe('4 sources')
    expect(result.current.newArticlesLabel).toBe(
      '2 new articles since you last looked',
    )
    expect(result.current.publisherLinks[0]).toEqual({
      name: 'BBC',
      url: 'https://example.com/entry-1',
      entryId: 'entry-1',
    })
    expect(result.current.articleUrl).toBe('https://example.com/entry-1')
    expect(result.current.articleId).toBe('entry-1')
  })

  it('toggles the inline source list', () => {
    const { result } = renderHook(() =>
      useBriefingItem({ item: makeBriefingItem() }),
    )

    expect(result.current.showSources).toBe(false)
    act(() => result.current.toggleSources())
    expect(result.current.showSources).toBe(true)
  })

  it('also items are not expandable', () => {
    const { result } = renderHook(() =>
      useBriefingItem({ item: makeBriefingItem({ tier: 'also' }) }),
    )

    expect(result.current.isExpandable).toBe(false)
  })
})
