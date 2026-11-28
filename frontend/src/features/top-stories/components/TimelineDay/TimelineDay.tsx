import { useId } from 'react'

import type { TopStoryItemOut } from '@/api/openapi'
import { cn } from '@/lib/utils'

import { formatDay } from '../../utils/formatDay'
import type { StoryStatus } from '../../utils/storyStatus'
import { TopStoryItem } from '../TopStoryItem'

export type TimelineEntry = { item: TopStoryItemOut; status: StoryStatus }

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

/** The dot on the timeline line, level with the title. Decorative: the
 * status chip on the item carries the meaning. */
const DOT: Record<StoryStatus, string> = {
  new: 'bg-gold',
  updated: 'border-2 border-gold bg-background',
  seen: 'border-2 border-muted-foreground/40 bg-background',
}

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
      <ol className="mt-2 ml-1 border-l border-border">
        {entries.map(({ item, status }) => (
          <li
            key={item.candidate_id}
            data-status={status}
            className="relative pl-5"
          >
            <span
              aria-hidden="true"
              className={cn(
                'absolute top-[1.45rem] -left-[5px] size-[9px] rounded-full',
                DOT[status],
              )}
            />
            <TopStoryItem
              item={item}
              status={status}
              isOpen={isOpen(item.candidate_id)}
              onToggle={() => onToggle(item.candidate_id)}
              previousSeenAt={previousSeenAt}
            />
          </li>
        ))}
      </ol>
    </section>
  )
}
