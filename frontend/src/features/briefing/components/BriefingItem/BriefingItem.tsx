import { ChevronRight, Lock } from 'lucide-react'

import type { BriefingItemOut } from '@/api/openapi'
import { StoryMarker } from '@/components/StoryMarker'
import { cn } from '@/lib/utils'

import { useBriefingItem } from './useBriefingItem'

export type BriefingItemProps = {
  item: BriefingItemOut
  number: number
  isOpen: boolean
  onToggle: () => void
}

const CHIP = 'rounded-full border border-border px-2.5 py-0.5'

export const BriefingItem = ({
  item,
  number,
  isOpen,
  onToggle,
}: BriefingItemProps) => {
  const {
    isExpandable,
    headlineSize,
    articleUrl,
    articleId,
    publisherLinks,
    sourcesLabel,
    newArticlesLabel,
    showSources,
    toggleSources,
    openLinkProps,
  } = useBriefingItem({ item })
  const headlineClass = cn(
    'min-w-0 text-left font-semibold leading-snug tracking-tight text-foreground',
    headlineSize,
  )
  const open = isExpandable && isOpen

  return (
    <article className="border-b border-border py-5">
      <div className="flex items-start gap-3.5">
        <span
          className={cn(
            'w-8 flex-none font-semibold leading-snug text-muted-foreground tabular-nums',
            headlineSize,
          )}
        >
          {number}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-start gap-2.5">
            {item.is_new && (
              <span
                role="img"
                aria-label="New"
                className="mt-[0.55em] size-2 flex-none rounded-full bg-gold"
              />
            )}
            {isExpandable ? (
              <button
                type="button"
                aria-expanded={open}
                onClick={onToggle}
                className={headlineClass}
              >
                {item.headline}
              </button>
            ) : (
              <a
                href={articleUrl}
                target="_blank"
                rel="noreferrer"
                className={cn(headlineClass, 'hover:underline')}
                {...(articleId ? openLinkProps(articleId) : {})}
              >
                {item.headline}
              </a>
            )}
          </div>

          <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[13px]">
            {item.tags.map((tag) => (
              <span key={tag.id} className={cn(CHIP, 'text-foreground/80')}>
                {tag.title}
              </span>
            ))}
            {item.regions.map((region) => (
              <span
                key={region.id}
                className={cn(CHIP, 'text-muted-foreground')}
              >
                {region.name}
              </span>
            ))}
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

          {item.story && (
            <StoryMarker
              storyId={item.story.id}
              title={item.story.title}
              updateCount={item.story.update_count}
              earlierUpdates={item.story.earlier_updates}
            />
          )}

          {open && (
            <div className="mt-4 border-t border-border pt-4">
              {item.summary ? (
                <p className="text-base leading-relaxed text-foreground">
                  {item.summary}
                </p>
              ) : (
                item.summary_pending && (
                  <p
                    role="status"
                    className="motion-safe:animate-pulse text-sm text-muted-foreground"
                  >
                    Writing a summary…
                  </p>
                )
              )}
              {newArticlesLabel && (
                <p className="mt-2.5 text-sm font-medium text-gold">
                  {newArticlesLabel}
                </p>
              )}
              {item.why && (
                <p className="mt-2.5 text-[13px] leading-normal text-muted-foreground">
                  {item.why}
                </p>
              )}
              <button
                type="button"
                aria-expanded={showSources}
                onClick={toggleSources}
                className="mt-3.5 inline-flex items-center gap-1 text-sm font-medium text-foreground hover:underline"
              >
                {`See all ${sourcesLabel}`}
                <ChevronRight aria-hidden="true" className="size-4" />
              </button>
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
          )}
        </div>
      </div>
    </article>
  )
}
