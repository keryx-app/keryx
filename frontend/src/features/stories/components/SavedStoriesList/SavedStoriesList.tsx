import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Spinner } from '@/components/ui/spinner'

import { SavedStoryItem } from '../SavedStoryItem'
import { useSavedStoriesList } from './useSavedStoriesList'

/** Bookmarked › Stories: the reader's saved stories, the most recently
 * active first, with infinite scroll. */
export const SavedStoriesList = () => {
  const {
    stories,
    isLoading,
    isRefetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  } = useSavedStoriesList()

  if (isLoading) return <LoadingIndicator label="Loading saved stories…" />

  if (isError) return <p>Failed to load saved stories.</p>

  return (
    <>
      {isRefetching && (
        <div className="flex items-center justify-center gap-2 py-2 text-sm text-muted-foreground">
          <Spinner />
          <span>Refreshing saved stories…</span>
        </div>
      )}
      {stories.length === 0 ? (
        <p>No saved stories yet.</p>
      ) : (
        <>
          <ul className="divide-y divide-border">
            {stories.map((story) => (
              <li key={story.id}>
                <SavedStoryItem story={story} />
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
