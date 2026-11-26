import type { TopStoryItemOut } from '@/api/openapi'

import { storyStatus } from './storyStatus'

export type SeenCounts = { new: number; updated: number }

/** How many of the period's stories are new and updated since the previous
 * visit, for the seen summary pill. */
export const seenCounts = (
  items: Pick<TopStoryItemOut, 'first_seen_at' | 'last_updated_at'>[],
  previousSeenAt: string | null,
): SeenCounts =>
  items.reduce<SeenCounts>(
    (counts, item) => {
      const status = storyStatus(item, previousSeenAt)
      if (status === 'new') counts.new += 1
      if (status === 'updated') counts.updated += 1
      return counts
    },
    { new: 0, updated: 0 },
  )
