/** "22 Nov". */
export const dayLabel = (iso: string, timeZone?: string): string =>
  new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone,
  }).format(new Date(iso))

const calendarDay = (date: Date, timeZone?: string): string =>
  new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone,
  }).format(date)

/** "Sat, 09:10", or "Today, 09:15" for today in the reader's time zone. */
export const timeLabel = (
  iso: string,
  now: Date = new Date(),
  timeZone?: string,
): string => {
  const date = new Date(iso)
  const time = new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone,
  }).format(date)
  const day =
    calendarDay(date, timeZone) === calendarDay(now, timeZone)
      ? 'Today'
      : new Intl.DateTimeFormat('en-GB', { weekday: 'short', timeZone }).format(
          date,
        )
  return `${day}, ${time}`
}

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['day', 24 * 60 * 60 * 1000],
  ['hour', 60 * 60 * 1000],
  ['minute', 60 * 1000],
]

/** "3 hours ago", "yesterday", "just now". */
export const timeAgo = (iso: string, now: Date = new Date()): string => {
  const elapsed = now.getTime() - Date.parse(iso)
  const format = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  for (const [unit, size] of UNITS) {
    if (elapsed >= size) return format.format(-Math.floor(elapsed / size), unit)
  }
  return 'just now'
}
