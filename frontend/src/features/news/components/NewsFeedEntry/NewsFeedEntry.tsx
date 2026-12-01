import { BrickWallIcon } from 'lucide-react'

import type { NewsEntryOut, ReaderEventSource } from '@/api/openapi'
import { BreakingBadge } from '@/components/BreakingBadge'
import { useTrackOpen } from '@/hooks/useTrackOpen'

import { BookmarkButton } from '../BookmarkButton'
import { EntityChip } from '../EntityChip'
import { formatRelativeTime } from './utils'

export type NewsFeedEntryProps = {
  entry: NewsEntryOut
  source: ReaderEventSource
  /** Starts the source line with "Breaking" (KER-266). */
  isBreaking?: boolean
}

export const NewsFeedEntry = ({
  entry,
  source,
  isBreaking = false,
}: NewsFeedEntryProps) => {
  const { openLinkProps } = useTrackOpen(source)

  return (
    <div className="flex gap-3 py-4 items-center">
      <div className="min-w-0 flex-1">
        <a
          href={entry.url}
          target="_blank"
          rel="noreferrer"
          className="font-medium hover:underline"
          {...openLinkProps(entry.id)}
        >
          {entry.title}
        </a>
        <p className="flex flex-wrap items-center text-sm text-muted-foreground">
          {isBreaking && (
            <>
              <BreakingBadge />
              <span aria-hidden="true">&nbsp;·&nbsp;</span>
            </>
          )}
          <span>{entry.news_feed.name}</span>
          {entry.is_paywalled && (
            <BrickWallIcon
              role="img"
              aria-label="Paywalled"
              className="ml-1 size-3.5"
            />
          )}
          {entry.tag && (
            <>
              <span aria-hidden="true"> | </span>
              <span className="px-1">{entry.tag.title}</span>
            </>
          )}
          <span aria-hidden="true"> | </span>
          <span>{formatRelativeTime(entry.date)}</span>
        </p>
        {entry.entities && entry.entities.length > 0 && (
          <div
            role="group"
            aria-label="Entities"
            className="mt-2 flex flex-wrap gap-1.5"
          >
            {entry.entities.map((entity) => (
              <EntityChip key={entity.id} entity={entity} />
            ))}
          </div>
        )}
      </div>
      <BookmarkButton entry={entry} />
    </div>
  )
}
