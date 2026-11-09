import { afterEach, describe, expect, it, vi } from 'vitest'

import type { NewsletterDraft } from '@/features/newsletter/types'

import {
  HOURS,
  WEEKDAYS,
  sameDraft,
  toDraft,
  toPayload,
} from './newsletterDraft'

const weekly: NewsletterDraft = {
  frequency: 'weekly',
  weekday: 'monday',
  send_hour: 7,
  timezone: 'Europe/Athens',
}

describe('newsletterDraft', () => {
  afterEach(() => vi.restoreAllMocks())

  it('has 24 hours and 7 weekdays', () => {
    expect(HOURS).toHaveLength(24)
    expect(HOURS[0]).toEqual({ value: 0, label: '00:00' })
    expect(HOURS[23]).toEqual({ value: 23, label: '23:00' })
    expect(WEEKDAYS.map((d) => d.label)).toEqual([
      'Mon',
      'Tue',
      'Wed',
      'Thu',
      'Fri',
      'Sat',
      'Sun',
    ])
  })

  it('turns a stored preference into a draft', () => {
    expect(
      toDraft({
        frequency: 'daily',
        send_hour: 8,
        weekday: null,
        timezone: 'Asia/Tokyo',
        next_send_at: '2026-11-09T23:00:00Z',
      }),
    ).toEqual({
      frequency: 'daily',
      weekday: 'monday',
      send_hour: 8,
      timezone: 'Asia/Tokyo',
    })
  })

  it('starts an Off draft at 07:00 in the browser timezone', () => {
    vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockReturnValue({
      timeZone: 'America/Chicago',
    } as Intl.ResolvedDateTimeFormatOptions)

    expect(toDraft(null)).toEqual({
      frequency: 'off',
      weekday: 'monday',
      send_hour: 7,
      timezone: 'America/Chicago',
    })
  })

  it('compares only the fields the frequency uses', () => {
    expect(sameDraft(weekly, { ...weekly })).toBe(true)
    expect(sameDraft(weekly, { ...weekly, weekday: 'friday' })).toBe(false)
    expect(sameDraft(weekly, { ...weekly, send_hour: 8 })).toBe(false)
    expect(sameDraft(weekly, { ...weekly, timezone: 'UTC' })).toBe(false)
    const daily = { ...weekly, frequency: 'daily' as const }
    expect(sameDraft(daily, { ...daily, weekday: 'friday' })).toBe(true)
    const off = { ...weekly, frequency: 'off' as const }
    expect(sameDraft(off, { ...off, send_hour: 9, timezone: 'UTC' })).toBe(true)
    expect(sameDraft(off, weekly)).toBe(false)
  })

  it('builds the PUT payload, with weekday only for weekly', () => {
    expect(toPayload(weekly)).toEqual({
      frequency: 'weekly',
      send_hour: 7,
      weekday: 'monday',
      timezone: 'Europe/Athens',
    })
    expect(toPayload({ ...weekly, frequency: 'daily' })).toEqual({
      frequency: 'daily',
      send_hour: 7,
      weekday: null,
      timezone: 'Europe/Athens',
    })
    expect(() => toPayload({ ...weekly, frequency: 'off' })).toThrow()
  })
})
