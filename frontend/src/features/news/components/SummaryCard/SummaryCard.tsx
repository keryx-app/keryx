import { ChevronDownIcon, SparklesIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Skeleton } from '@/components/ui/skeleton'
import { Spinner } from '@/components/ui/spinner'

import { formatRelativeTime } from '../NewsFeedEntry/utils'
import { formatStaleReasons, formatWindowHours } from './utils'
import { useSummaryCard } from './useSummaryCard'

export const SummaryCard = () => {
  const { summary, isLoading, isError, isTriggering, generate } =
    useSummaryCard()

  if (isError) return null

  if (isLoading || summary?.status === 'pending') {
    return (
      <div className="rounded-xl border border-border p-4 sm:p-6">
        <div className="flex items-center gap-3">
          <Skeleton className="size-5 shrink-0 rounded-full" />
          <div className="min-w-0 flex-1 space-y-2">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-3 w-32" />
          </div>
          <Skeleton className="size-4 shrink-0" />
        </div>
        <div className="mt-4 space-y-3 border-t border-border pt-4">
          <Skeleton className="h-3 w-full" />
          <Skeleton className="h-3 w-5/6" />
          <Skeleton className="h-3 w-2/3" />
        </div>
      </div>
    )
  }

  if (summary === null) {
    return (
      <div className="flex flex-col gap-4 rounded-xl border border-border p-4 sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <div className="flex items-start gap-3">
          <SparklesIcon
            aria-hidden="true"
            className="size-5 shrink-0 text-gold"
          />
          <div>
            <p className="font-semibold">Catch up on the latest news</p>
            <p className="text-sm text-muted-foreground">
              No summary generated yet
            </p>
            <p className="mt-3 text-sm text-muted-foreground">
              Get a quick overview of the stories you may have missed.
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={generate}
          disabled={isTriggering}
          className="shrink-0 self-start border-gold/40 bg-gold/10 text-gold hover:bg-gold/20 sm:self-center"
        >
          <SparklesIcon aria-hidden="true" className="size-4" />
          Generate summary
        </Button>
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
