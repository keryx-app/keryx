import { Bookmark, Lock } from 'lucide-react'

import type { StoryPageUpdateOut } from '@/api/openapi'
import { BreakingBadge } from '@/components/BreakingBadge'
import { cn } from '@/lib/utils'

import { useStoryUpdateItem } from './useStoryUpdateItem'

export type StoryUpdateItemProps = {
  update: StoryPageUpdateOut
  isLatest: boolean
  isLast: boolean
  onToggleBookmark: (articleId: string, bookmarked: boolean) => void
  timeZone?: string
}

/** One update on a story's timeline: when it started, its headline and
 * summary, and the articles that covered it. */
export const StoryUpdateItem = ({
  update,
  isLatest,
  isLast,
  onToggleBookmark,
  timeZone,
}: StoryUpdateItemProps) => {
  const { day, time, sources, articles, moreLabel, showMore } =
    useStoryUpdateItem({ update, timeZone })

  return (
    <li
      id={`update-${update.id}`}
      className="grid scroll-mt-6 grid-cols-[20px_minmax(0,1fr)] gap-x-3.5 sm:grid-cols-[84px_20px_minmax(0,1fr)] sm:gap-x-4"
    >
      <div className="hidden pt-0.5 text-right sm:block">
        <p className="text-[13px] font-semibold">{day}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">{time}</p>
      </div>
      <div aria-hidden="true" className="flex flex-col items-center">
        <span
          className={cn(
            'mt-1.5 flex-none rounded-full',
            isLatest
              ? 'size-[13px] bg-gold'
              : 'size-[11px] border-2 border-muted-foreground/60 bg-background',
          )}
        />
        {!isLast && <span className="mt-1 w-0.5 flex-1 bg-border" />}
      </div>
      <article className={cn('min-w-0', isLast ? 'pb-2' : 'pb-9')}>
        <p className="text-xs font-semibold text-muted-foreground sm:hidden">
          {`${day} · ${time} · ${sources}`}
        </p>
        {isLatest && (
          <span className="mt-1 inline-block rounded-full border border-gold px-2.5 py-px text-xs font-medium text-gold sm:mt-0">
            Latest
          </span>
        )}
        <h2
          className={cn(
            'mt-1.5 leading-snug font-semibold tracking-tight text-foreground',
            isLatest ? 'text-2xl' : 'text-xl',
          )}
        >
          {update.headline}
        </h2>
        {update.is_breaking && (
          <p className="mt-1 text-sm">
            <BreakingBadge />
          </p>
        )}
        {update.summary ? (
          <p
            className={cn(
              'mt-2.5 leading-relaxed',
              isLatest
                ? 'text-base text-foreground'
                : 'text-[15px] text-foreground/80',
            )}
          >
            {update.summary}
          </p>
        ) : (
          update.summary_pending && (
            <p
              role="status"
              className="mt-2.5 text-sm text-muted-foreground motion-safe:animate-pulse"
            >
              Writing a summary…
            </p>
          )
        )}
        <ul className="mt-3.5 divide-y divide-border/60 text-sm sm:divide-y-0 sm:space-y-1">
          {articles.map((article) => (
            <li key={article.id} className="flex items-center gap-2 py-1.5">
              <span className="hidden w-28 flex-none truncate text-muted-foreground sm:block">
                {article.publisher}
              </span>
              <span className="min-w-0 flex-1">
                <a
                  href={article.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-foreground hover:underline"
                >
                  {article.title}
                </a>
                <span className="block text-xs text-muted-foreground sm:hidden">
                  {article.publisher}
                </span>
              </span>
              {article.is_paywalled && (
                <span className="inline-flex flex-none items-center gap-1 rounded-full bg-muted px-2 py-px text-xs text-foreground/80">
                  <Lock aria-hidden="true" className="size-3" />
                  Paywall
                </span>
              )}
              <button
                type="button"
                aria-label={
                  article.bookmarked
                    ? `Remove bookmark: ${article.title}`
                    : `Bookmark: ${article.title}`
                }
                aria-pressed={article.bookmarked}
                onClick={() =>
                  onToggleBookmark(article.id, !article.bookmarked)
                }
                className={cn(
                  '-m-1 flex-none rounded p-2.5 hover:bg-muted',
                  article.bookmarked ? 'text-gold' : 'text-muted-foreground',
                )}
              >
                <Bookmark
                  aria-hidden="true"
                  className={cn('size-4', article.bookmarked && 'fill-current')}
                />
              </button>
            </li>
          ))}
        </ul>
        {moreLabel && (
          <button
            type="button"
            onClick={showMore}
            className="mt-1.5 min-h-11 text-sm font-medium text-foreground hover:underline"
          >
            {moreLabel}
          </button>
        )}
      </article>
    </li>
  )
}
