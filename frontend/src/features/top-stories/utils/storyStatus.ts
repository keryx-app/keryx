import type { TopStoryItemOut } from '@/api/openapi'

export type StoryStatus = 'new' | 'updated' | 'seen'

/**
 * Whether a story is new or updated since the reader's previous visit to
 * News.
 *
 * - A first-time reader (`previousSeenAt` null) sees no markers.
 * - New: the story's first article came after the previous visit.
 * - Updated: the story existed at the previous visit and gained an article
 *   since.
 */
export const storyStatus = (
  item: Pick<TopStoryItemOut, 'first_seen_at' | 'last_updated_at'>,
  previousSeenAt: string | null,
): StoryStatus => {
  if (previousSeenAt === null) return 'seen'

  const seenAt = Date.parse(previousSeenAt)
  if (Date.parse(item.first_seen_at) > seenAt) return 'new'
  if (Date.parse(item.last_updated_at) > seenAt) return 'updated'
  return 'seen'
}
