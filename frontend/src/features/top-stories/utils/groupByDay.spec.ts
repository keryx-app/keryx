import { describe, expect, it } from 'vitest'

import { groupByDay } from './groupByDay'

const item = (rank: number, last_updated_at: string) => ({
  rank,
  last_updated_at,
})

describe('groupByDay', () => {
  it('runs days newest first and stories by rank within a day', () => {
    const groups = groupByDay(
      [
        item(3, '2026-11-22T10:00:00Z'),
        item(1, '2026-11-21T10:00:00Z'),
        item(2, '2026-11-22T08:00:00Z'),
        item(4, '2026-11-20T10:00:00Z'),
      ],
      'UTC',
    )

    expect(groups.map((g) => g.day)).toEqual([
      '2026-11-22',
      '2026-11-21',
      '2026-11-20',
    ])
    expect(groups[0].items.map((i) => i.rank)).toEqual([2, 3])
  })

  it('keeps the newest latest-article time of each day', () => {
    const [group] = groupByDay(
      [item(1, '2026-11-22T08:00:00Z'), item(2, '2026-11-22T10:00:00Z')],
      'UTC',
    )

    expect(group.latest).toBe('2026-11-22T10:00:00Z')
  })

  it('uses the reader’s time zone to pick the day', () => {
    // 23:30Z on the 21st is already the 22nd in Athens (UTC+2).
    const late = item(1, '2026-11-21T23:30:00Z')

    expect(groupByDay([late], 'UTC')[0].day).toBe('2026-11-21')
    expect(groupByDay([late], 'Europe/Athens')[0].day).toBe('2026-11-22')
  })

  it('returns no groups for no stories', () => {
    expect(groupByDay([], 'UTC')).toEqual([])
  })
})
