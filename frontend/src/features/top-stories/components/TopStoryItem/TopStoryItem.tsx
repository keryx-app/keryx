import { Link } from '@tanstack/react-router'
import { ArrowRight, ChevronDown, ChevronRight, Lock } from 'lucide-react'

import type { TopStoryItemOut } from '@/api/openapi'
import { BookmarkToggle } from '@/components/BookmarkToggle'
import { BREAKING_FRAME, BreakingBadge } from '@/components/BreakingBadge'
import { ShareButton } from '@/components/ShareButton'
import { StoryMarker } from '@/components/StoryMarker'
import { StoryTldr } from '@/components/StoryTldr'
import { cn } from '@/lib/utils'

import type { StoryStatus } from '../../utils/storyStatus'
import { useTopStoryItem } from './useTopStoryItem'

export type TopStoryItemProps = {
  item: TopStoryItemOut
  status: StoryStatus
  isOpen: boolean
  onToggle: () => void
  /** The reader's previous visit to News, to mark updates that are new. */
  previousSeenAt?: string | null
}

const CHIP = 'rounded-full border border-border px-2.5 py-0.5'

/** Seen stories get no chip. */
const STATUS_CHIP: Record<
  Exclude<StoryStatus, 'seen'>,
  { label: string; className: string }
> = {
  new: { label: 'New', className: 'border-gold text-gold' },
  updated: {
    label: 'Updated',
    className: 'border-dashed border-gold text-gold',
  },
}

/** One story in the Top stories timeline. The title row expands it, and
 * the share button (KER-280) and bookmark beside it share and save the
 * whole story (KER-246); tags are static chips. Collapsed, it shows the
 * title row, the chips and the first two lines of the story's TLDR
 * (KER-286); open, the whole TLDR sits above the updates. */
export const TopStoryItem = ({
  item,
  status,
  isOpen,
  onToggle,
  previousSeenAt = null,
}: TopStoryItemProps) => {
  const {
    title,
    isStory,
    updateCountLabel,
    timeline,
    storyId,
    shareUrl,
    marker,
    publisherLinks,
    sourcesLabel,
    matchedLine,
    toggle,
    showSources,
    toggleSources,
    openLinkProps,
    isSaved,
    saveLabel,
    toggleSaved,
  } = useTopStoryItem({ item, isOpen, onToggle, previousSeenAt })

  return (
    <article
      data-breaking={item.is_breaking || undefined}
      className={cn('py-4', item.is_breaking && BREAKING_FRAME)}
    >
      {/* On phones the title gets the full width on its own line, under a
       * meta row (rank, update count, chevron) with the actions pinned to
       * its right (KER-312). From `sm` up everything sits on one row. */}
      <div className="relative sm:flex sm:items-start sm:gap-1.5">
        <button
          type="button"
          aria-expanded={isOpen}
          onClick={toggle}
          className="flex w-full min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1.5 text-left sm:w-auto sm:flex-1 sm:flex-nowrap sm:items-start"
        >
          <span className="flex-none text-xs font-medium text-muted-foreground tabular-nums sm:mt-[0.4em]">
            {`#${item.rank}`}
          </span>
          <span className="order-last min-w-0 basis-full text-lg leading-snug font-semibold tracking-tight text-foreground sm:order-none sm:flex-1 sm:basis-auto">
            {title}
          </span>
          {updateCountLabel && (
            <span className="flex-none text-xs font-medium whitespace-nowrap text-muted-foreground sm:mt-[0.4em]">
              {updateCountLabel}
            </span>
          )}
          <ChevronDown
            aria-hidden="true"
            className={cn(
              'size-5 flex-none text-muted-foreground transition-transform sm:mt-[0.3em]',
              isOpen && 'rotate-180',
            )}
          />
        </button>
        <div className="absolute -top-0.5 right-0 flex flex-none items-center gap-0.5 sm:static sm:mt-[0.1em]">
          <ShareButton url={shareUrl} title={title} label="Share story" />
          <BookmarkToggle
            pressed={isSaved}
            onToggle={toggleSaved}
            label={saveLabel}
          />
        </div>
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[13px]">
        {item.is_breaking && <BreakingBadge variant="chip" />}
        {item.tags.map((tag) => (
          <span key={tag.id} className={cn(CHIP, 'text-foreground/80')}>
            {tag.title}
          </span>
        ))}
        {item.regions.map((region) => (
          <span key={region.id} className={cn(CHIP, 'text-muted-foreground')}>
            {region.name}
          </span>
        ))}
        {status !== 'seen' && (
          <span
            className={cn(CHIP, 'font-medium', STATUS_CHIP[status].className)}
          >
            {STATUS_CHIP[status].label}
          </span>
        )}
        {item.is_paywalled && (
          <span
            className={cn(
              CHIP,
              'inline-flex items-center gap-1 bg-muted font-medium text-foreground/80',
            )}
          >
            <Lock aria-hidden="true" className="size-3" />
            Paywall
          </span>
        )}
      </div>

      {!isOpen && item.tldr && (
        <p className="mt-2.5 line-clamp-2 text-sm leading-normal text-foreground/80">
          {item.tldr}
        </p>
      )}

      {isOpen && (
        <>
          {item.tldr && (
            <StoryTldr text={item.tldr} size="card" className="mt-3.5" />
          )}
          {isStory && (
            <ol aria-label="Updates in this period" className="mt-3.5">
              {timeline.map((update, index) => (
                <li key={update.id} className="flex gap-3">
                  <div
                    aria-hidden="true"
                    className="flex w-[9px] flex-none flex-col items-center"
                  >
                    <span
                      className={cn(
                        'mt-1.5 size-[9px] flex-none rounded-full',
                        update.isNew
                          ? 'bg-gold'
                          : 'border-[1.5px] border-muted-foreground/60',
                      )}
                    />
                    {index < timeline.length - 1 && (
                      <span className="my-1 w-px flex-1 bg-border" />
                    )}
                  </div>
                  <div className={cn(index < timeline.length - 1 && 'pb-3')}>
                    <p className="text-xs text-muted-foreground">
                      <time dateTime={update.date}>{update.meta}</time>
                      {update.isNew && (
                        <span className="font-medium text-gold">
                          {' · New since your visit'}
                        </span>
                      )}
                    </p>
                    <p className="mt-0.5 text-[15px] leading-snug font-medium text-foreground">
                      <Link
                        to="/stories/$storyId"
                        params={{ storyId }}
                        hash={`update-${update.id}`}
                        className="hover:underline"
                      >
                        {update.headline}
                      </Link>
                    </p>
                    {update.summary && (
                      <p className="mt-1.5 text-sm leading-relaxed text-foreground/80">
                        {update.summary}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          )}

          {marker && <StoryMarker label="Earlier in this story" {...marker} />}

          <p className="mt-2.5 text-sm leading-relaxed text-muted-foreground">
            {publisherLinks.map((publisher, index) => (
              <span key={publisher.name}>
                {index > 0 && ' · '}
                <a
                  href={publisher.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-foreground/80 underline decoration-border underline-offset-[3px]"
                  {...openLinkProps(publisher.entryId)}
                >
                  {publisher.name}
                </a>
              </span>
            ))}
            {` · ${sourcesLabel}`}
          </p>

          <div className="mt-4 border-t border-border pt-4">
            {!isStory && item.summary && (
              <p className="text-base leading-relaxed text-foreground">
                {item.summary}
              </p>
            )}
            <p className="mt-2.5 text-[13px] leading-normal text-muted-foreground">
              {matchedLine}
            </p>
            <div className="mt-3.5 flex flex-wrap items-center gap-x-5 gap-y-2">
              <button
                type="button"
                aria-expanded={showSources}
                onClick={toggleSources}
                className="inline-flex items-center gap-1 text-sm font-medium text-foreground hover:underline"
              >
                {`See all ${sourcesLabel}`}
                <ChevronRight aria-hidden="true" className="size-4" />
              </button>
              <Link
                to="/stories/$storyId"
                params={{ storyId }}
                className="inline-flex items-center gap-1 text-sm font-medium text-foreground hover:underline"
              >
                View story
                <ArrowRight aria-hidden="true" className="size-4" />
              </Link>
            </div>
            {showSources && (
              <ul className="mt-3 space-y-2">
                {item.articles.map((article) => (
                  <li key={article.id} className="text-sm">
                    <a
                      href={article.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-foreground hover:underline"
                      {...openLinkProps(article.id)}
                    >
                      {article.title}
                    </a>
                    <span className="text-muted-foreground">
                      {` · ${article.publisher}`}
                      {article.is_paywalled && ' · Paywall'}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </article>
  )
}
