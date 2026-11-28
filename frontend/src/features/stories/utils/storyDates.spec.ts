import { describe, expect, it } from 'vitest'

import { dayLabel, timeAgo, timeLabel } from './storyDates'

const NOW = new Date('2026-11-28T12:00:00Z')

describe('storyDates', () => {
  it('labels the day', () => {
    expect(dayLabel('2026-11-22T09:10:00Z', 'UTC')).toBe('22 Nov')
  })

  it('labels the time with the weekday, or Today', () => {
    expect(timeLabel('2026-11-22T09:10:00Z', NOW, 'UTC')).toBe('Sun, 09:10')
    expect(timeLabel('2026-11-28T09:15:00Z', NOW, 'UTC')).toBe('Today, 09:15')
  })

  it('says how long ago the story last changed', () => {
    expect(timeAgo('2026-11-28T09:00:00Z', NOW)).toBe('3 hours ago')
    expect(timeAgo('2026-11-27T10:00:00Z', NOW)).toBe('yesterday')
    expect(timeAgo('2026-11-28T11:59:30Z', NOW)).toBe('just now')
  })
})
