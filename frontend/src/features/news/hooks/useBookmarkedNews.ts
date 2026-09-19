import { useInfiniteQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../api/newsApi'

const PAGE_SIZE = 10

export const useBookmarkedNews = () => {
  const {
    data,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useInfiniteQuery({
    queryKey: [QueryKeys.Bookmarks],
    queryFn: async ({ pageParam }) => {
      const response = await newsApi.listBookmarks(PAGE_SIZE, pageParam)
      return response.data
    },
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.reduce(
        (total, page) => total + page.items.length,
        0,
      )
      return loaded < lastPage.pagination.total ? loaded : undefined
    },
    staleTime: 60_000,
  })

  return {
    news: data?.pages.flatMap((page) => page.items) ?? [],
    total: data?.pages[0]?.pagination.total ?? 0,
    isLoading,
    isFetching: isFetching && !isFetchingNextPage,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  }
}
