import type { Period } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

import { PeriodSwitch } from '../PeriodSwitch'
import { PersonalizedSwitch } from '../PersonalizedSwitch'
import { SeenSummary } from '../SeenSummary'
import { Timeline } from '../Timeline'
import { TimelineDay } from '../TimelineDay'
import { useTopStoriesPanel } from './useTopStoriesPanel'

export type TopStoriesPanelProps = {
  /** Owned by the route (`?period`). */
  period: Period
  onPeriodChange: (period: Period) => void
  /** Owned by the route (`?personalized=false`). */
  personalized: boolean
  onPersonalizedChange: (personalized: boolean) => void
  /** The reader's previous visit to News, null on their first. */
  previousSeenAt: string | null
  timeZone?: string
}

/** The Top stories tab: the toolbar, the intro line and the timeline. The
 * states sit below the toolbar so its switches stay usable. */
export const TopStoriesPanel = ({
  period,
  onPeriodChange,
  personalized,
  onPersonalizedChange,
  previousSeenAt,
  timeZone,
}: TopStoriesPanelProps) => {
  const {
    isLoading,
    isError,
    retry,
    isEmpty,
    intro,
    ranked,
    days,
    items,
    isOpen,
    toggle,
  } = useTopStoriesPanel({ period, personalized, previousSeenAt, timeZone })

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <PeriodSwitch value={period} onChange={onPeriodChange} />
          <PersonalizedSwitch
            checked={personalized}
            onCheckedChange={onPersonalizedChange}
          />
        </div>
        {!isLoading && !isError && (
          <SeenSummary
            items={items}
            previousSeenAt={previousSeenAt}
            timeZone={timeZone}
          />
        )}
      </div>

      {isLoading && (
        <ol className="ml-1 flex flex-col gap-6 border-l border-border py-2 pl-5">
          {[0, 1, 2].map((key) => (
            <li key={key} className="flex flex-col gap-2">
              <Skeleton className="h-6 w-3/4" />
              <Skeleton className="h-4 w-1/2" />
            </li>
          ))}
        </ol>
      )}

      {isError && (
        <div role="alert" className="flex items-center gap-3 text-sm">
          <p className="text-muted-foreground">
            Couldn’t load the top stories.
          </p>
          <Button variant="outline" size="sm" onClick={retry}>
            Retry
          </Button>
        </div>
      )}

      {isEmpty && (
        <p className="text-sm text-muted-foreground">
          Nothing in this period yet.
        </p>
      )}

      {intro && <p className="text-sm text-muted-foreground">{intro}</p>}

      {ranked.length > 0 && (
        <Timeline
          entries={ranked}
          isOpen={isOpen}
          onToggle={toggle}
          previousSeenAt={previousSeenAt}
        />
      )}

      {days.length > 0 && (
        <div>
          {days.map((day) => (
            <TimelineDay
              key={day.day}
              date={day.date}
              entries={day.entries}
              isOpen={isOpen}
              onToggle={toggle}
              timeZone={timeZone}
              previousSeenAt={previousSeenAt}
            />
          ))}
        </div>
      )}
    </div>
  )
}
