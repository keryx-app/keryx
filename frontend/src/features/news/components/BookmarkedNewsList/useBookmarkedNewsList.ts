import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'

export const useBookmarkedNewsList = () => {
  const {
    news,
    isLoading,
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
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  }
}
