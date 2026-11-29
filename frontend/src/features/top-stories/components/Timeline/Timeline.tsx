import type { TopStoryItemOut } from '@/api/openapi'
import { cn } from '@/lib/utils'

import type { StoryStatus } from '../../utils/storyStatus'
import { TopStoryItem } from '../TopStoryItem'

export type TimelineEntry = { item: TopStoryItemOut; status: StoryStatus }

export type TimelineProps = {
  entries: TimelineEntry[]
  isOpen: (candidateId: string) => boolean
  onToggle: (candidateId: string) => void
  /** The reader's previous visit to News, to mark updates that are new. */
  previousSeenAt?: string | null
  className?: string
}

/** The dot on the timeline line, level with the title. Decorative: the
 * status chip on the item carries the meaning. */
const DOT: Record<StoryStatus, string> = {
  new: 'bg-gold',
  updated: 'border-2 border-gold bg-background',
  seen: 'border-2 border-muted-foreground/40 bg-background',
}

/** Stories on the timeline line, in the order given. */
export const Timeline = ({
  entries,
  isOpen,
  onToggle,
  previousSeenAt = null,
  className,
}: TimelineProps) => (
  <ol className={cn('ml-1 border-l border-border', className)}>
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
)
