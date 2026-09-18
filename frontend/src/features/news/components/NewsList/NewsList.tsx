import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Spinner } from '@/components/ui/spinner'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { NewsGroup } from '../NewsGroup'
import { useNewsList } from './useNewsList'

export const NewsList = () => {
  const {
    news,
    isLoading,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  } = useNewsList()

  if (isLoading) return <LoadingIndicator label="Loading news…" />

  if (isError) return <p>Failed to load news.</p>

  if (news.length === 0) return <p>No news to show.</p>

  return (
    <>
      <ul className="divide-y divide-border">
        {news.map((item) => (
          <li key={item.id}>
            {item.type === 'group' ? (
              <NewsGroup group={item} />
            ) : (
              <NewsFeedEntry entry={item} />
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
  )
}
