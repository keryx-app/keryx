import { describe, expect, it } from 'vitest'

import { formatStaleReasons, formatWindowHours } from './utils'

describe('formatWindowHours', () => {
  it('returns the whole-hour span for an exact window', () => {
    expect(
      formatWindowHours('2026-09-20T00:00:00Z', '2026-09-20T12:00:00Z'),
    ).toBe(12)
  })

  it('rounds down just under the half-hour mark', () => {
    expect(
      formatWindowHours('2026-09-20T00:00:00Z', '2026-09-20T12:29:00Z'),
    ).toBe(12)
  })

  it('rounds up past the half-hour mark', () => {
    expect(
      formatWindowHours('2026-09-20T00:00:00Z', '2026-09-20T12:31:00Z'),
    ).toBe(13)
  })
})

describe('formatStaleReasons', () => {
  it('returns an empty string for no reasons', () => {
    expect(formatStaleReasons([])).toBe('')
  })

  it('formats a single known reason', () => {
    expect(formatStaleReasons(['age'])).toBe('generated a while ago')
  })

  it('joins multiple reasons with "and"', () => {
    expect(formatStaleReasons(['new_content', 'age'])).toBe(
      'new stories since this was generated and generated a while ago',
    )
  })

  it('falls back to the raw value for an unrecognized reason', () => {
    expect(formatStaleReasons(['something_else'])).toBe('something_else')
  })
})
