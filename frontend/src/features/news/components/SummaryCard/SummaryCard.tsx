import { ChevronDownIcon, SparklesIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Spinner } from '@/components/ui/spinner'

import { formatRelativeTime } from '../NewsFeedEntry/utils'
import { formatStaleReasons, formatWindowHours } from './utils'
import { useSummaryCard } from './useSummaryCard'

export const SummaryCard = () => {
  const { summary, isLoading, isError, isTriggering, generate } =
    useSummaryCard()

  if (isLoading || isError) return null

  if (summary === null) {
    return (
      <div className="flex items-center gap-3 py-4">
        <SparklesIcon
          aria-hidden="true"
          className="size-5 shrink-0 text-gold"
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={generate}
          disabled={isTriggering}
        >
          Generate summary
        </Button>
      </div>
    )
  }

  if (summary.status === 'pending') {
    return (
      <div className="flex items-center gap-3 py-4">
        <Spinner />
        <span className="text-sm text-muted-foreground">
          Generating your summary…
        </span>
      </div>
    )
  }

  if (summary.status === 'failed') {
    return (
      <div className="flex items-center justify-between gap-3 py-4">
        <span className="text-sm text-muted-foreground">
          Something went wrong generating your summary.
        </span>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={generate}
          disabled={isTriggering}
        >
          Retry
        </Button>
      </div>
    )
  }

  if (summary.topics.length === 0) {
    return (
      <div className="flex items-center gap-3 py-4">
        <SparklesIcon
          aria-hidden="true"
          className="size-5 shrink-0 text-gold"
        />
        <span className="text-sm text-muted-foreground">
          Nothing new since your last visit.
        </span>
      </div>
    )
  }

  const windowHours = formatWindowHours(
    summary.window_start,
    summary.window_end,
  )
  const storyLabel = summary.topics.length === 1 ? 'story' : 'stories'
  const staleNote = formatStaleReasons(summary.stale_reasons)
  const generatedAt = summary.completed_at ?? summary.created_at

  return (
    <Collapsible defaultOpen>
      <CollapsibleTrigger className="group flex w-full items-center gap-3 py-4 text-left">
        <SparklesIcon
          aria-hidden="true"
          className="size-5 shrink-0 text-gold"
        />
        <div className="min-w-0 flex-1">
          <p className="font-medium">
            Catch up on the last {windowHours} hours
          </p>
          <p className="text-sm text-muted-foreground">
            {summary.topics.length} {storyLabel} · generated{' '}
            {formatRelativeTime(generatedAt)}
            {staleNote && <> · {staleNote}</>}
          </p>
        </div>
        <ChevronDownIcon
          aria-hidden="true"
          className="size-4 shrink-0 text-muted-foreground transition-transform group-data-[panel-open]:rotate-180"
        />
      </CollapsibleTrigger>
      <CollapsiblePanel>
        <div className="space-y-4 border-t border-border pt-4 pb-2">
          {summary.topics.map((topic) => (
            <div key={topic.id}>
              <p className="text-xs font-semibold tracking-wide text-gold uppercase">
                {topic.tag.title}
              </p>
              <p className="text-sm">{topic.text}</p>
              <span className="text-xs text-muted-foreground">
                {topic.sources_count}{' '}
                {topic.sources_count === 1 ? 'source' : 'sources'} ›
              </span>
            </div>
          ))}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={generate}
            disabled={isTriggering}
          >
            Regenerate
          </Button>
        </div>
      </CollapsiblePanel>
    </Collapsible>
  )
}
