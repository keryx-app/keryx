import { describe, expect, it } from 'vitest'

import { formatNextSend } from './formatNextSend'

describe('formatNextSend', () => {
  it("formats the next send in the reader's timezone", () => {
    expect(formatNextSend('2026-11-16T05:00:00Z', 'Europe/Athens')).toBe(
      'Monday 16 Nov, 07:00 (Europe/Athens)',
    )
  })

  it('crosses the date line when the timezone does', () => {
    expect(formatNextSend('2026-11-09T23:00:00Z', 'Asia/Tokyo')).toBe(
      'Tuesday 10 Nov, 08:00 (Asia/Tokyo)',
    )
  })

  it('shows midnight as 00:00', () => {
    expect(formatNextSend('2026-11-10T00:00:00Z', 'UTC')).toBe(
      'Tuesday 10 Nov, 00:00 (UTC)',
    )
  })
})
