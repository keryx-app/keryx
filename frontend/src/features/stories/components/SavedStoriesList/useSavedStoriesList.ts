import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useSavedStories } from '../../api/queries/useSavedStories'

export const useSavedStoriesList = () => {
  const {
    stories,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useSavedStories()

  const sentinelRef = useIntersectionObserver({
    onIntersect: fetchNextPage,
    enabled: hasNextPage && !isFetchingNextPage,
  })

  return {
    stories,
    isLoading,
    // A refetch over stories already on screen (e.g. after saving one, or
    // a window refocus). The first load is covered by isLoading instead.
    isRefetching: isFetching && !isLoading,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  }
}
