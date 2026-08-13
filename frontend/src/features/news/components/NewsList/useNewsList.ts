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
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  }
}
