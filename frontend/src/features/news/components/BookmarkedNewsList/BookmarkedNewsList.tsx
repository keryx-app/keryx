import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Spinner } from '@/components/ui/spinner'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { useBookmarkedNewsList } from './useBookmarkedNewsList'

export const BookmarkedNewsList = () => {
  const {
    news,
    isLoading,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  } = useBookmarkedNewsList()

  if (isLoading) return <LoadingIndicator label="Loading bookmarks…" />

  if (isError) return <p>Failed to load bookmarks.</p>

  if (news.length === 0) return <p>No bookmarked news yet.</p>

  return (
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
  )
}
