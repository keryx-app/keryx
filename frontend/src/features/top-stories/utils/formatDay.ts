/** A short day like "Fri 20 Nov", in `timeZone` (the browser's by default).
 * Used by the seen summary pill and the timeline's day headers. */
export const formatDay = (iso: string, timeZone?: string): string =>
  new Intl.DateTimeFormat('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    timeZone,
  })
    .format(new Date(iso))
    .replace(',', '')
