import { describe, expect, it } from 'vitest'

import { isNewSince, storyStatus } from './storyStatus'

const SEEN_AT = '2026-11-20T12:00:00Z'

const story = (first_seen_at: string, ...updateDates: string[]) => ({
  first_seen_at,
  period_updates: updateDates.map((date, index) => ({
    id: `u${index}`,
    headline: `Update ${index}`,
    summary: null,
    date,
    publisher_count: 1,
  })),
})

describe('storyStatus', () => {
  it('shows no marker to a first-time reader', () => {
    expect(
      storyStatus(story('2026-11-22T08:00:00Z', '2026-11-22T08:00:00Z'), null),
    ).toBe('seen')
  })

  it('is new when the first article came after the previous visit', () => {
    expect(
      storyStatus(
        story('2026-11-21T08:00:00Z', '2026-11-21T08:00:00Z'),
        SEEN_AT,
      ),
    ).toBe('new')
  })

  it('is updated when an update started after the previous visit', () => {
    expect(
      storyStatus(
        story(
          '2026-11-19T08:00:00Z',
          '2026-11-19T08:00:00Z',
          '2026-11-21T09:00:00Z',
        ),
        SEEN_AT,
      ),
    ).toBe('updated')
  })

  it('is seen when only more outlets covered an update the reader saw', () => {
    // The single update started before the visit; later articles on it
    // don't make the story "updated".
    expect(
      storyStatus(
        story('2026-11-19T08:00:00Z', '2026-11-19T08:00:00Z'),
        SEEN_AT,
      ),
    ).toBe('seen')
  })

  it('treats a first article exactly at the visit as already there', () => {
    expect(
      storyStatus(story(SEEN_AT, SEEN_AT, '2026-11-21T09:00:00Z'), SEEN_AT),
    ).toBe('updated')
  })

  it('treats an update starting exactly at the visit as seen', () => {
    expect(storyStatus(story('2026-11-19T08:00:00Z', SEEN_AT), SEEN_AT)).toBe(
      'seen',
    )
  })

  it('compares instants, not strings, across UTC offsets', () => {
    // 13:00+02:00 is 11:00Z, before the 12:00Z visit.
    expect(
      storyStatus(
        story('2026-11-19T08:00:00Z', '2026-11-20T13:00:00+02:00'),
        SEEN_AT,
      ),
    ).toBe('seen')
  })
})

describe('isNewSince', () => {
  it('is false for a first-time reader', () => {
    expect(isNewSince('2026-11-22T08:00:00Z', null)).toBe(false)
  })

  it('is true only for updates that started after the visit', () => {
    expect(isNewSince('2026-11-21T08:00:00Z', SEEN_AT)).toBe(true)
    expect(isNewSince(SEEN_AT, SEEN_AT)).toBe(false)
  })
})
