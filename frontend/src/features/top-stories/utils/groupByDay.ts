import type { TopStoryItemOut } from '@/api/openapi'

type DayItem = Pick<TopStoryItemOut, 'rank' | 'last_updated_at'>

export type DayGroup<T extends DayItem> = {
  /** The calendar day in the reader's time zone, as `YYYY-MM-DD`. */
  day: string
  /** The newest `last_updated_at` in the group, for formatting the header. */
  latest: string
  items: T[]
}

/** `YYYY-MM-DD` of an instant in `timeZone` (the en-CA locale formats dates
 * that way). */
const calendarDay = (iso: string, timeZone?: string): string =>
  new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone,
  }).format(new Date(iso))

/**
 * Groups stories by the calendar day of their latest article in the reader's
 * time zone. Days run newest first, and stories within a day run by rank.
 * `timeZone` defaults to the browser's.
 */
export const groupByDay = <T extends DayItem>(
  items: T[],
  timeZone?: string,
): DayGroup<T>[] => {
  const groups = new Map<string, DayGroup<T>>()

  for (const item of items) {
    const day = calendarDay(item.last_updated_at, timeZone)
    const group = groups.get(day)
    if (!group) {
      groups.set(day, { day, latest: item.last_updated_at, items: [item] })
      continue
    }
    group.items.push(item)
    if (Date.parse(item.last_updated_at) > Date.parse(group.latest)) {
      group.latest = item.last_updated_at
    }
  }

  return [...groups.values()]
    .sort((a, b) => b.day.localeCompare(a.day))
    .map((group) => ({
      ...group,
      items: [...group.items].sort((a, b) => a.rank - b.rank),
    }))
}
