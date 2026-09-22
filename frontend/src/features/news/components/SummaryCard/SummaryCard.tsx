import type { ReactNode } from 'react'
import { ChevronDownIcon, SparklesIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Skeleton } from '@/components/ui/skeleton'

import { formatRelativeTime } from '../NewsFeedEntry/utils'
import { formatStaleReasons, formatWindowHours } from './utils'
import { useSummaryCard } from './useSummaryCard'

const CardShell = ({ children }: { children: ReactNode }) => (
  <div className="my-4 rounded-xl border border-gold/30 bg-[#141414] p-4 sm:my-6 sm:p-6">
    {children}
  </div>
)

export const SummaryCard = () => {
  const { summary, isLoading, isError, isTriggering, generate } =
    useSummaryCard()

  if (isError) return null

  if (isLoading || summary?.status === 'pending') {
    return (
      <CardShell>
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
          </div>
        </div>
        <div className="mt-4 space-y-3">
          <Skeleton className="h-3 w-full" />
          <Skeleton className="h-3 w-5/6" />
          <Skeleton className="h-3 w-2/3" />
        </div>
      </CardShell>
    )
  }

  if (summary === null) {
    return (
      <CardShell>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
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
      </CardShell>
    )
  }

  if (summary.status === 'failed') {
    return (
      <CardShell>
        <div className="flex items-center justify-between gap-3">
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
      </CardShell>
    )
  }

  if (summary.topics.length === 0) {
    return (
      <CardShell>
        <div className="flex items-center gap-3">
          <SparklesIcon
            aria-hidden="true"
            className="size-5 shrink-0 text-gold"
          />
          <span className="text-sm text-muted-foreground">
            Nothing new since your last visit.
          </span>
        </div>
      </CardShell>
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
    <CardShell>
      <Collapsible defaultOpen>
        <CollapsibleTrigger className="group flex w-full items-center gap-3 text-left">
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
          <div className="mt-4 space-y-4 border-t border-border pt-4">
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
              variant="outline"
              size="sm"
              onClick={generate}
              disabled={isTriggering}
              className="border-gold/40 bg-gold/10 text-gold hover:bg-gold/20"
            >
              <SparklesIcon aria-hidden="true" className="size-4" />
              Regenerate
            </Button>
          </div>
        </CollapsiblePanel>
      </Collapsible>
    </CardShell>
  )
}
