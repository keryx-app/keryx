/** "Monday 16 Nov, 07:00 (Europe/Athens)". Built from parts rather than
 * one formatted string, whose punctuation ("at", commas) varies between
 * ICU versions. */
export const formatNextSend = (
  nextSendAt: string,
  timezone: string,
): string => {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: timezone,
    weekday: 'long',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(nextSendAt))
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? ''
  return `${part('weekday')} ${part('day')} ${part('month')}, ${part('hour')}:${part('minute')} (${timezone})`
}
