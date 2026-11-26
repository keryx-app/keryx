import type { TopStoryItemOut } from '@/api/openapi'

import { formatDay } from '../../utils/formatDay'
import { seenCounts } from '../../utils/seenCounts'

export type UseSeenSummaryArgs = {
  items: Pick<TopStoryItemOut, 'first_seen_at' | 'last_updated_at'>[]
  previousSeenAt: string | null
  timeZone?: string
}

/**
 * The pill's text: "6 new · 1 updated since Fri 20 Nov", leaving out a zero
 * part, or "Nothing new since …" when both are zero. Null for a first-time
 * reader, who gets no pill.
 */
export const useSeenSummary = ({
  items,
  previousSeenAt,
  timeZone,
}: UseSeenSummaryArgs): string | null => {
  if (previousSeenAt === null) return null

  const counts = seenCounts(items, previousSeenAt)
  const since = `since ${formatDay(previousSeenAt, timeZone)}`
  const parts = [
    counts.new > 0 ? `${counts.new} new` : null,
    counts.updated > 0 ? `${counts.updated} updated` : null,
  ].filter((part) => part !== null)

  return parts.length > 0
    ? `${parts.join(' · ')} ${since}`
    : `Nothing new ${since}`
}
