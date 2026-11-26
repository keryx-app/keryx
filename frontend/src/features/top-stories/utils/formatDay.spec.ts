import { describe, expect, it } from 'vitest'

import { formatDay } from './formatDay'

describe('formatDay', () => {
  it('formats a short weekday, day and month', () => {
    expect(formatDay('2026-11-20T12:00:00Z', 'UTC')).toBe('Fri 20 Nov')
  })

  it('uses the given time zone', () => {
    // 23:30Z on Fri 20 Nov is already Sat 21 Nov in Athens (UTC+2).
    expect(formatDay('2026-11-20T23:30:00Z', 'Europe/Athens')).toBe(
      'Sat 21 Nov',
    )
  })
})
