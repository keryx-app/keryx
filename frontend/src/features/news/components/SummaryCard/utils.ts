const MILLISECONDS_PER_HOUR = 60 * 60 * 1000

export const formatWindowHours = (
  windowStart: string,
  windowEnd: string,
): number => {
  const elapsedMs =
    new Date(windowEnd).getTime() - new Date(windowStart).getTime()
  return Math.round(elapsedMs / MILLISECONDS_PER_HOUR)
}

const STALE_REASON_LABELS: Record<string, string> = {
  new_content: 'new stories since this was generated',
  age: 'generated a while ago',
  preferences_changed:
    'your topic preferences changed since this was generated',
}

export const formatStaleReasons = (reasons: string[]): string =>
  reasons.map((reason) => STALE_REASON_LABELS[reason] ?? reason).join(' and ')
