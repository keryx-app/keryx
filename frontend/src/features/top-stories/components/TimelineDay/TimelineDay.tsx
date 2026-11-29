import { useId } from 'react'

import { formatDay } from '../../utils/formatDay'
import { Timeline } from '../Timeline'
import type { TimelineEntry } from '../Timeline'

export type TimelineDayProps = {
  /** Any instant on the day, for the header. */
  date: string
  entries: TimelineEntry[]
  isOpen: (candidateId: string) => boolean
  onToggle: (candidateId: string) => void
  timeZone?: string
  /** The reader's previous visit to News, to mark updates that are new. */
  previousSeenAt?: string | null
}

/** One day of the timeline: a date header over that day's stories. */
export const TimelineDay = ({
  date,
  entries,
  isOpen,
  onToggle,
  timeZone,
  previousSeenAt = null,
}: TimelineDayProps) => {
  const headingId = useId()

  return (
    <section aria-labelledby={headingId} className="mt-6 first:mt-0">
      <h3
        id={headingId}
        className="flex items-baseline gap-2 text-xs font-semibold tracking-wide uppercase"
      >
        {formatDay(date, timeZone)}
        <span className="font-normal tracking-normal text-muted-foreground normal-case">
          {`${entries.length} ${entries.length === 1 ? 'story' : 'stories'}`}
        </span>
      </h3>
      <Timeline
        className="mt-2"
        entries={entries}
        isOpen={isOpen}
        onToggle={onToggle}
        previousSeenAt={previousSeenAt}
      />
    </section>
  )
}
