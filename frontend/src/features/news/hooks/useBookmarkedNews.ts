import { useInfiniteQuery } from '@tanstack/react-query'

import { SortDirection } from '@/api/openapi'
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
      // KER-126: the Bookmarked tab reads oldest bookmark first, so a newly
      // saved entry lands at the end of the list rather than the top.
      const response = await newsApi.listBookmarks(
        SortDirection.Asc,
        PAGE_SIZE,
        pageParam,
      )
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
