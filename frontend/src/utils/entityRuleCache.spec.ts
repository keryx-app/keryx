import type { InfiniteData } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import type {
  ItemsInner,
  NewsEntryEntityOut,
  NewsEntryOut,
  PaginatedNewsOut,
} from '@/api/openapi'

import { patchEntityRuleInNewsCache } from './entityRuleCache'

const ada: NewsEntryEntityOut = {
  id: 'e-ada',
  name: 'Ada Lovelace',
  rule: null,
}
const grace: NewsEntryEntityOut = {
  id: 'e-grace',
  name: 'Grace Hopper',
  rule: 'less',
}

const entry = (id: string, entities?: NewsEntryEntityOut[]): NewsEntryOut => ({
  id,
  title: `Story ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-11-25T10:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  entities,
})

const cache = (items: ItemsInner[]): InfiniteData<PaginatedNewsOut> => ({
  pageParams: [0],
  pages: [{ items, pagination: { total: items.length, limit: 10, offset: 0 } }],
})

const tag = {
  id: 't1',
  title: 'AI',
  category: { id: 'c1', name: 'Technology' },
}

describe('patchEntityRuleInNewsCache', () => {
  it('sets the rule on every standalone entry that has the entity', () => {
    const data = cache([
      { ...entry('1', [ada, grace]), type: 'entry' },
      { ...entry('2', [ada]), type: 'entry' },
    ])

    const patched = patchEntityRuleInNewsCache(data, 'e-ada', 'follow')

    const items = patched.pages[0].items
    expect(items[0].type === 'entry' && items[0].entities).toEqual([
      { ...ada, rule: 'follow' },
      grace,
    ])
    expect(items[1].type === 'entry' && items[1].entities).toEqual([
      { ...ada, rule: 'follow' },
    ])
  })

  it('sets the rule on entries inside a group', () => {
    const data = cache([
      {
        type: 'group',
        id: 'g1',
        title: 'Group',
        tag,
        entries: [entry('1', [ada]), entry('2', [grace])],
      },
    ])

    const patched = patchEntityRuleInNewsCache(data, 'e-ada', 'mute')

    const group = patched.pages[0].items[0]
    expect(group.type === 'group' && group.entries[0].entities).toEqual([
      { ...ada, rule: 'mute' },
    ])
    expect(group.type === 'group' && group.entries[1].entities).toEqual([grace])
  })

  it('clears the rule when given null', () => {
    const data = cache([{ ...entry('1', [grace]), type: 'entry' }])

    const patched = patchEntityRuleInNewsCache(data, 'e-grace', null)

    const item = patched.pages[0].items[0]
    expect(item.type === 'entry' && item.entities).toEqual([
      { ...grace, rule: null },
    ])
  })

  it('leaves entries without the entity, or without entities, unchanged', () => {
    const without = { ...entry('1', [grace]), type: 'entry' as const }
    const missing = { ...entry('2'), type: 'entry' as const }
    const data = cache([without, missing])

    const patched = patchEntityRuleInNewsCache(data, 'e-ada', 'follow')

    expect(patched.pages[0].items[0]).toBe(without)
    expect(patched.pages[0].items[1]).toBe(missing)
  })

  it('does not mutate its input', () => {
    const data = cache([{ ...entry('1', [ada]), type: 'entry' }])
    const before = structuredClone(data)

    patchEntityRuleInNewsCache(data, 'e-ada', 'follow')

    expect(data).toEqual(before)
  })
})
