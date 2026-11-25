import { describe, expect, it } from 'vitest'

import {
  publisherLinks,
  representativeArticle,
  sourcesLabel,
} from './storySources'
import type { StorySources } from './storySources'

const article = (id: string, publisher: string) => ({
  id,
  title: `Title ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-11-13T08:00:00Z',
  publisher,
  is_paywalled: false,
})

const story = (overrides: Partial<StorySources> = {}): StorySources => ({
  publishers: [],
  articles: [],
  representative_entry_id: '',
  ...overrides,
})

describe('storySources', () => {
  it('finds the representative article, falling back to the first', () => {
    const item = story({
      representative_entry_id: 'b',
      articles: [article('a', 'BBC'), article('b', 'AP')],
    })
    expect(representativeArticle(item)?.id).toBe('b')
    expect(
      representativeArticle({ ...item, representative_entry_id: 'zz' })?.id,
    ).toBe('a')
  })

  it('has no representative article when there are no articles', () => {
    expect(representativeArticle(story())).toBeUndefined()
  })

  it('links each publisher to its newest article', () => {
    const item = story({
      publishers: ['BBC', 'AP', 'Gone'],
      articles: [article('a', 'BBC'), article('b', 'AP'), article('c', 'BBC')],
    })
    expect(publisherLinks(item)).toEqual([
      { name: 'BBC', url: 'https://example.com/a', entryId: 'a' },
      { name: 'AP', url: 'https://example.com/b', entryId: 'b' },
    ])
  })

  it('labels the source count', () => {
    expect(sourcesLabel(1)).toBe('1 source')
    expect(sourcesLabel(4)).toBe('4 sources')
  })
})
