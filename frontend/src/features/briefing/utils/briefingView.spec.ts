import { describe, expect, it } from 'vitest'

import { makeBriefingItem } from '../testFixtures'
import {
  formatSince,
  formatWeekday,
  groupIntoTiers,
  isExpandable,
  newArticlesLabel,
  publisherLinks,
  representativeArticle,
  sourcesLabel,
} from './briefingView'

const article = (id: string, publisher: string) => ({
  id,
  title: `Title ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-11-13T08:00:00Z',
  publisher,
  is_paywalled: false,
})

describe('groupIntoTiers', () => {
  it('orders tiers lead, topics, world, also and numbers across them', () => {
    const items = [
      makeBriefingItem({ candidate_id: 'w', tier: 'world', position: 3 }),
      makeBriefingItem({ candidate_id: 't', tier: 'topics', position: 2 }),
      makeBriefingItem({ candidate_id: 'l', tier: 'lead', position: 1 }),
      makeBriefingItem({ candidate_id: 'a', tier: 'also', position: 4 }),
    ]

    const tiers = groupIntoTiers(items)

    expect(tiers.map((tier) => tier.id)).toEqual([
      'lead',
      'topics',
      'world',
      'also',
    ])
    expect(
      tiers.flatMap((tier) =>
        tier.items.map(({ item, number }) => [item.candidate_id, number]),
      ),
    ).toEqual([
      ['l', 1],
      ['t', 2],
      ['w', 3],
      ['a', 4],
    ])
  })

  it('leaves out empty tiers and numbers what is left from 1', () => {
    const tiers = groupIntoTiers([
      makeBriefingItem({ candidate_id: 'b', tier: 'topics', position: 5 }),
      makeBriefingItem({ candidate_id: 'a', tier: 'topics', position: 4 }),
    ])

    expect(tiers).toHaveLength(1)
    expect(tiers[0].label).toBe('Your topics')
    expect(tiers[0].description).toBe('Picked by what you follow')
    expect(
      tiers[0].items.map(({ item, number }) => [item.candidate_id, number]),
    ).toEqual([
      ['a', 1],
      ['b', 2],
    ])
  })
})

describe('item helpers', () => {
  it('only also items are not expandable', () => {
    expect(isExpandable(makeBriefingItem({ tier: 'lead' }))).toBe(true)
    expect(isExpandable(makeBriefingItem({ tier: 'also' }))).toBe(false)
  })

  it('finds the representative article, falling back to the first', () => {
    const item = makeBriefingItem({
      representative_entry_id: 'b',
      articles: [article('a', 'BBC'), article('b', 'AP')],
    })
    expect(representativeArticle(item)?.id).toBe('b')
    expect(
      representativeArticle({ ...item, representative_entry_id: 'zz' })?.id,
    ).toBe('a')
  })

  it('links each publisher to its newest article', () => {
    const item = makeBriefingItem({
      publishers: ['BBC', 'AP', 'Gone'],
      articles: [article('a', 'BBC'), article('b', 'AP'), article('c', 'BBC')],
    })
    expect(publisherLinks(item)).toEqual([
      { name: 'BBC', url: 'https://example.com/a', entryId: 'a' },
      { name: 'AP', url: 'https://example.com/b', entryId: 'b' },
    ])
  })

  it('labels source and new-article counts', () => {
    expect(sourcesLabel(1)).toBe('1 source')
    expect(sourcesLabel(4)).toBe('4 sources')
    expect(newArticlesLabel(null)).toBeNull()
    expect(newArticlesLabel(0)).toBeNull()
    expect(newArticlesLabel(1)).toBe('1 new article since you last looked')
    expect(newArticlesLabel(3)).toBe('3 new articles since you last looked')
  })

  it('formats the window start as weekday and 24-hour time', () => {
    expect(formatSince('2026-11-10T18:20:00Z', 'UTC')).toBe('Tuesday 18:20')
    expect(formatWeekday('2026-11-10T18:20:00Z', 'UTC')).toBe('Tuesday')
  })
})
