import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Spinner } from '@/components/ui/spinner'

import { NewsVoteButtons } from '../NewsVoteButtons'
import { formatRelativeTime } from './utils'
import { useNewsList } from './useNewsList'

export const NewsList = () => {
  const {
    news: items,
    isLoading,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  } = useNewsList()

  // Group items aren't rendered yet -- the feed's UI hasn't caught up to the
  // backend's grouping support -- so they're skipped here rather than
  // crashing on fields (url, news_source, a single vote) that only exist on
  // a standalone entry.
  const news = items.filter((item) => item.type !== 'group')

  if (isLoading) return <LoadingIndicator label="Loading news…" />

  if (isError) return <p>Failed to load news.</p>

  if (news.length === 0) return <p>No news to show.</p>

  return (
    <>
      <ul className="divide-y divide-border">
        {news.map((item) => (
          <li key={item.id} className="flex gap-3 py-4 items-center">
            <NewsVoteButtons newsEntryId={item.id} vote={item.vote ?? null} />
            <div className="min-w-0 flex-1">
              <a
                href={item.url}
                target="_blank"
                rel="noreferrer"
                className="font-medium hover:underline"
              >
                {item.title}
              </a>
              <p className="flex flex-wrap items-center text-sm text-muted-foreground">
                <span>{item.news_source.name}</span>
                {item.tag && (
                  <>
                    <span aria-hidden="true"> | </span>
                    <span className="px-1">{item.tag.title}</span>
                  </>
                )}
                <span aria-hidden="true"> | </span>
                <span>{formatRelativeTime(item.date)}</span>
              </p>
            </div>
          </li>
        ))}
      </ul>
      {hasNextPage && (
        <div ref={sentinelRef} className="flex justify-center py-6">
          {isFetchingNextPage && <Spinner />}
        </div>
      )}
    </>
  )
}
