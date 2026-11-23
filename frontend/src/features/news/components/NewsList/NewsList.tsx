import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Spinner } from '@/components/ui/spinner'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { NewsGroup } from '../NewsGroup'
import { useNewsList } from './useNewsList'

export const NewsList = () => {
  const {
    news,
    isLoading,
    isRefetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  } = useNewsList()

  if (isLoading) return <LoadingIndicator label="Loading news…" />

  if (isError) return <p>Failed to load news.</p>

  return (
    <>
      {isRefetching && (
        <div className="flex items-center justify-center gap-2 py-2 text-sm text-muted-foreground">
          <Spinner />
          <span>Refreshing news…</span>
        </div>
      )}
      {news.length === 0 ? (
        <p>No news to show.</p>
      ) : (
        <>
          <ul className="divide-y divide-border">
            {news.map((item) => (
              <li key={item.id}>
                {item.type === 'group' ? (
                  <NewsGroup group={item} source="feed" />
                ) : (
                  <NewsFeedEntry entry={item} source="feed" />
                )}
              </li>
            ))}
          </ul>
          {hasNextPage && (
            <div ref={sentinelRef} className="flex justify-center py-6">
              {isFetchingNextPage && <Spinner />}
            </div>
          )}
        </>
      )}
    </>
  )
}
