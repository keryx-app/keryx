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
    // Mirrors useUserNews's staleTime (frontend/src/features/news/hooks/useUserNews.ts):
    // BookmarkedNewsList unmounts when its tab isn't active (Tabs.Panel
    // defaults to keepMounted: false), so without this every tab switch
    // back to "Bookmarked" would refetch. BookmarkButton's mutation
    // (features/news/components/BookmarkButton/useBookmarkButton.ts)
    // invalidates this query directly on every add/remove regardless of
    // staleTime, so real changes are never masked by it.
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
