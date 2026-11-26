import { describe, expect, it } from 'vitest'

import { seenCounts } from './seenCounts'

const SEEN_AT = '2026-11-20T12:00:00Z'

const items = [
  // new
  {
    first_seen_at: '2026-11-21T08:00:00Z',
    last_updated_at: '2026-11-21T09:00:00Z',
  },
  {
    first_seen_at: '2026-11-22T08:00:00Z',
    last_updated_at: '2026-11-22T09:00:00Z',
  },
  // updated
  {
    first_seen_at: '2026-11-19T08:00:00Z',
    last_updated_at: '2026-11-22T09:00:00Z',
  },
  // seen
  {
    first_seen_at: '2026-11-17T08:00:00Z',
    last_updated_at: '2026-11-18T09:00:00Z',
  },
]

describe('seenCounts', () => {
  it('counts new and updated stories', () => {
    expect(seenCounts(items, SEEN_AT)).toEqual({ new: 2, updated: 1 })
  })

  it('counts nothing for a first-time reader', () => {
    expect(seenCounts(items, null)).toEqual({ new: 0, updated: 0 })
  })

  it('counts nothing for an empty period', () => {
    expect(seenCounts([], SEEN_AT)).toEqual({ new: 0, updated: 0 })
  })
})
