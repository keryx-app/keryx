import { BrickWallIcon } from 'lucide-react'

import type { NewsEntryOut, ReaderEventSource } from '@/api/openapi'
import { useTrackOpen } from '@/hooks/useTrackOpen'

import { BookmarkButton } from '../BookmarkButton'
import { formatRelativeTime } from './utils'

export type NewsFeedEntryProps = {
  entry: NewsEntryOut
  source: ReaderEventSource
}

export const NewsFeedEntry = ({ entry, source }: NewsFeedEntryProps) => {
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
      </div>
      <BookmarkButton entry={entry} />
    </div>
  )
}
