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
  shownUpdateCount: number
}

const dateLabel = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
})

/** The listed updates with a short date ("20 Nov"), and how many of the
 * story's updates aren't listed: every update except the ones the item
 * shows and the earlier ones in the list. */
export const useStoryMarker = ({
  updateCount,
  earlierUpdates,
  shownUpdateCount,
}: UseStoryMarkerArgs) =>
  useMemo(() => {
    const hidden = Math.max(
      0,
      updateCount - shownUpdateCount - earlierUpdates.length,
    )
    return {
      updates: earlierUpdates.map((update) => ({
        ...update,
        dateLabel: dateLabel.format(new Date(update.date)),
      })),
      moreLabel:
        hidden > 0 ? `+${hidden} more update${hidden === 1 ? '' : 's'}` : null,
    }
  }, [updateCount, earlierUpdates, shownUpdateCount])
