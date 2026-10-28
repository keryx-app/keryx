import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Spinner } from '@/components/ui/spinner'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { useBookmarkedNewsList } from './useBookmarkedNewsList'

export const BookmarkedNewsList = () => {
  const {
    news,
    isLoading,
    isRefetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  } = useBookmarkedNewsList()

  if (isLoading) return <LoadingIndicator label="Loading bookmarks…" />

  if (isError) return <p>Failed to load bookmarks.</p>

  return (
    <>
      {isRefetching && (
        <div
          role="status"
          className="flex items-center justify-center gap-2 py-2 text-sm text-muted-foreground"
        >
          <Spinner aria-hidden="true" />
          <span>Refreshing bookmarks…</span>
        </div>
      )}
      {news.length === 0 ? (
        <p>No bookmarked news yet.</p>
      ) : (
        <>
          <ul className="divide-y divide-border">
            {news.map((item) => (
              <li key={item.id}>
                <NewsFeedEntry entry={item} />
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
