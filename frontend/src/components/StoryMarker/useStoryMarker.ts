import { useMemo } from 'react'

export type StoryMarkerUpdate = {
  id: string
  headline: string
  /** ISO timestamp of when the update started. */
  date: string
}

type UseStoryMarkerArgs = {
  updateCount: number
  earlierUpdates: StoryMarkerUpdate[]
}

const dateLabel = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
})

/** The listed updates with a short date ("20 Nov"), and how many of the
 * story's other updates aren't listed: every update except the one the item
 * shows and the earlier ones in the list. */
export const useStoryMarker = ({
  updateCount,
  earlierUpdates,
}: UseStoryMarkerArgs) =>
  useMemo(() => {
    const hidden = Math.max(0, updateCount - 1 - earlierUpdates.length)
    return {
      updates: earlierUpdates.map((update) => ({
        ...update,
        dateLabel: dateLabel.format(new Date(update.date)),
      })),
      moreLabel:
        hidden > 0 ? `+${hidden} more update${hidden === 1 ? '' : 's'}` : null,
    }
  }, [updateCount, earlierUpdates])
