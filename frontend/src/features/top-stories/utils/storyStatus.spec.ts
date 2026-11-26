import { describe, expect, it } from 'vitest'

import { storyStatus } from './storyStatus'

const SEEN_AT = '2026-11-20T12:00:00Z'

const story = (first_seen_at: string, last_updated_at: string) => ({
  first_seen_at,
  last_updated_at,
})

describe('storyStatus', () => {
  it('shows no marker to a first-time reader', () => {
    expect(
      storyStatus(story('2026-11-22T08:00:00Z', '2026-11-22T09:00:00Z'), null),
    ).toBe('seen')
  })

  it('is new when the first article came after the previous visit', () => {
    expect(
      storyStatus(
        story('2026-11-21T08:00:00Z', '2026-11-22T09:00:00Z'),
        SEEN_AT,
      ),
    ).toBe('new')
  })

  it('is updated when the story existed before and gained an article since', () => {
    expect(
      storyStatus(
        story('2026-11-19T08:00:00Z', '2026-11-22T09:00:00Z'),
        SEEN_AT,
      ),
    ).toBe('updated')
  })

  it('is seen when nothing arrived since the previous visit', () => {
    expect(
      storyStatus(
        story('2026-11-17T08:00:00Z', '2026-11-18T09:00:00Z'),
        SEEN_AT,
      ),
    ).toBe('seen')
  })

  it('treats a first article exactly at the visit as already there', () => {
    expect(storyStatus(story(SEEN_AT, '2026-11-21T09:00:00Z'), SEEN_AT)).toBe(
      'updated',
    )
  })

  it('treats a latest article exactly at the visit as seen', () => {
    expect(storyStatus(story('2026-11-19T08:00:00Z', SEEN_AT), SEEN_AT)).toBe(
      'seen',
    )
  })

  it('compares instants, not strings, across UTC offsets', () => {
    // 13:00+02:00 is 11:00Z, before the 12:00Z visit.
    expect(
      storyStatus(
        story('2026-11-20T13:00:00+02:00', '2026-11-20T13:30:00+02:00'),
        SEEN_AT,
      ),
    ).toBe('seen')
  })
})
