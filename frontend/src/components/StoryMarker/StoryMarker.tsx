import { Link } from '@tanstack/react-router'
import { ChevronRight, Layers } from 'lucide-react'

import type { StoryMarkerUpdate } from './useStoryMarker'
import { useStoryMarker } from './useStoryMarker'

export type StoryMarkerProps = {
  /** The story's title. */
  title: string
  /** Every update of the story, including the one the item shows. */
  updateCount: number
  /** The most recent updates before the one the item shows, newest first. */
  earlierUpdates: StoryMarkerUpdate[]
  /** Replaces "Part of <title>", e.g. where the title is already the item's
   * headline. */
  label?: string
  /** How many of the story's updates the item itself shows. */
  shownUpdateCount?: number
  /** The story's id: when given, the marker links to its page (KER-231). */
  storyId?: string
}

/** "Part of a bigger story": shown under an item whose update belongs to a
 * story with earlier developments. Shared by the Briefing, Top stories and
 * All news, so it takes plain props, never a feature's API type. */
export const StoryMarker = ({
  title,
  updateCount,
  earlierUpdates,
  label,
  shownUpdateCount = 1,
  storyId,
}: StoryMarkerProps) => {
  const { updates, moreLabel } = useStoryMarker({
    updateCount,
    earlierUpdates,
    shownUpdateCount,
  })

  return (
    <aside
      aria-label={label ?? `Part of ${title}`}
      className="mt-4 rounded-lg border border-border bg-muted/40 px-3.5 py-3"
    >
      <p className="flex items-center gap-2 text-[13px] text-muted-foreground">
        <Layers aria-hidden="true" className="size-3.5 flex-none" />
        {label ?? (
          <>
            <span>Part of</span>
            <span className="font-semibold text-foreground">{title}</span>
          </>
        )}
        {storyId && (
          <Link
            to="/stories/$storyId"
            params={{ storyId }}
            aria-label={`View story: ${title}`}
            className="-my-2 ml-auto inline-flex min-h-11 flex-none items-center gap-0.5 font-medium text-foreground/80 hover:text-foreground hover:underline"
          >
            View story
            <ChevronRight aria-hidden="true" className="size-3.5" />
          </Link>
        )}
      </p>
      {updates.length > 0 && (
        <ol className="mt-2.5 space-y-2 pl-0.5">
          {updates.map((update) => (
            <li
              key={update.id}
              className="flex items-baseline gap-2.5 text-[13px]"
            >
              <span
                aria-hidden="true"
                className="size-[7px] flex-none -translate-y-px rounded-full border-[1.5px] border-muted-foreground/60"
              />
              <time
                dateTime={update.date}
                className="w-12 flex-none text-muted-foreground tabular-nums"
              >
                {update.dateLabel}
              </time>
              <span className="text-foreground/80">{update.headline}</span>
            </li>
          ))}
        </ol>
      )}
      {moreLabel && (
        <p className="mt-2 pl-5 text-[13px] text-muted-foreground">
          {moreLabel}
        </p>
      )}
    </aside>
  )
}
