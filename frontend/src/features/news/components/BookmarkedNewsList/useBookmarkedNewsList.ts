import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'

export const useBookmarkedNewsList = () => {
  const {
    news,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useBookmarkedNews()

  const sentinelRef = useIntersectionObserver({
    onIntersect: fetchNextPage,
    enabled: hasNextPage && !isFetchingNextPage,
  })

  return {
    news,
    isLoading,
    // A full-list refetch over bookmarks already on screen (e.g. window
    // refocus). The first load is covered by isLoading instead.
    isRefetching: isFetching && !isLoading,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  }
}
