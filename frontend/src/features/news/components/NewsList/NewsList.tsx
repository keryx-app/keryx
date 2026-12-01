import { BREAKING_FRAME } from '@/components/BreakingBadge'
import { LoadingIndicator } from '@/components/LoadingIndicator'
import { StoryMarker } from '@/components/StoryMarker'
import { Spinner } from '@/components/ui/spinner'
import { cn } from '@/lib/utils'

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
              <li
                key={item.id}
                data-breaking={item.is_breaking || undefined}
                className={cn(item.is_breaking && cn(BREAKING_FRAME, 'my-2'))}
              >
                {item.type === 'group' ? (
                  <NewsGroup group={item} source="feed" />
                ) : (
                  <NewsFeedEntry
                    entry={item}
                    source="feed"
                    isBreaking={item.is_breaking}
                  />
                )}
                {item.story && (
                  <div className="-mt-2 pb-4">
                    <StoryMarker
                      storyId={item.story.id}
                      title={item.story.title}
                      updateCount={item.story.update_count}
                      earlierUpdates={item.story.earlier_updates}
                    />
                  </div>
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
