import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useUserNews } from '../../hooks/useUserNews'

export const useNewsList = () => {
  const {
    news,
    isLoading,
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
    isFetchingNextPage,
    isError,
    hasNextPage,
    sentinelRef,
  }
}
