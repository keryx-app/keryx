import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useUserNews } from '../../hooks/useUserNews'

export const useNewsList = () => {
  const {
    news,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useUserNews()

  const sentinelRef = useIntersectionObserver({
    onIntersect: fetchNextPage,
    enabled: hasNextPage && !isFetchingNextPage,
  })

  return {
    news,
    isLoading,
    // A full-list refetch over news that is already on screen (window
    // refocus, topic save). The first load is covered by isLoading instead.
    isRefetching: isFetching && !isLoading,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  }
}
