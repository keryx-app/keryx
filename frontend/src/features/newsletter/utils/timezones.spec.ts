import { afterEach, describe, expect, it, vi } from 'vitest'

import { browserTimezone, listTimezones } from './timezones'

describe('timezones', () => {
  afterEach(() => vi.restoreAllMocks())

  it("reads the browser's timezone", () => {
    vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockReturnValue({
      timeZone: 'Europe/Athens',
    } as Intl.ResolvedDateTimeFormatOptions)

    expect(browserTimezone()).toBe('Europe/Athens')
  })

  it('lists IANA timezones, sorted', () => {
    const zones = listTimezones()

    expect(zones).toContain('Europe/Athens')
    expect(zones).toContain('America/New_York')
    expect([...zones].sort()).toEqual(zones)
  })

  it('includes a timezone the runtime does not list, without duplicates', () => {
    expect(listTimezones('UTC').filter((z) => z === 'UTC')).toEqual(['UTC'])
    expect(
      listTimezones('Europe/Athens').filter((z) => z === 'Europe/Athens'),
    ).toEqual(['Europe/Athens'])
  })
})
