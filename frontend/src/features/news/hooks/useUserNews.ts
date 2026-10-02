import { useInfiniteQuery } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../api/newsApi'

const PAGE_SIZE = 10

export const useUserNews = () => {
  const { tagId } = useSearch({ from: '/news' })

  const {
    data,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useInfiniteQuery({
    queryKey: [QueryKeys.News, tagId],
    queryFn: async ({ pageParam }) => {
      const response = await newsApi.listNews(tagId, PAGE_SIZE, pageParam)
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
    // Refetch when the tab regains focus so news stays current for a user
    // coming back after a while. NewsList renders this silently — the
    // existing list stays on screen and items swap in when it resolves — so
    // there is no loading-screen flash. staleTime throttles it to at most
    // once a minute. Remounting on navigation and the connection coming back
    // are still suppressed: those would refetch with nothing useful to show
    // for it. queryClient.invalidateQueries still forces a refetch of active
    // observers regardless of staleTime, so the topic-save refresh path is
    // unaffected.
    staleTime: 60_000,
    refetchOnWindowFocus: true,
    refetchOnReconnect: false,
  })

  return {
    news: data?.pages.flatMap((page) => page.items) ?? [],
    isLoading,
    // isFetching is also true while a next page is loading; callers that want
    // "a full-list refetch is in flight" (e.g. after a topic change) should
    // not see next-page fetches, so isFetchingNextPage is excluded here and
    // exposed separately for the bottom-of-list spinner instead.
    isFetching: isFetching && !isFetchingNextPage,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  }
}
