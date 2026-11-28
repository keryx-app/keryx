import type { TopStoryItemOut } from '@/api/openapi'

export type StoryStatus = 'new' | 'updated' | 'seen'

/**
 * Whether a story is new or updated since the reader's previous visit to
 * News.
 *
 * - A first-time reader (`previousSeenAt` null) sees no markers.
 * - New: the story's first article in the period came after the previous
 *   visit.
 * - Updated: the story existed at the previous visit and one of its updates
 *   in the period started since (KER-228). More outlets covering an update
 *   the reader already saw don't count.
 */
export const storyStatus = (
  item: Pick<TopStoryItemOut, 'first_seen_at' | 'period_updates'>,
  previousSeenAt: string | null,
): StoryStatus => {
  if (previousSeenAt === null) return 'seen'

  const seenAt = Date.parse(previousSeenAt)
  if (Date.parse(item.first_seen_at) > seenAt) return 'new'
  if (item.period_updates.some((update) => Date.parse(update.date) > seenAt)) {
    return 'updated'
  }
  return 'seen'
}

/** Whether an update started after the reader's previous visit. */
export const isNewSince = (date: string, previousSeenAt: string | null) =>
  previousSeenAt !== null && Date.parse(date) > Date.parse(previousSeenAt)
