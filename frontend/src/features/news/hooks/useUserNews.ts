import { useInfiniteQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../api/newsApi'

const PAGE_SIZE = 10

export const useUserNews = () => {
  const {
    data,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useInfiniteQuery({
    queryKey: [QueryKeys.News],
    queryFn: async ({ pageParam }) => {
      const response = await newsApi.listNews(PAGE_SIZE, pageParam)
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
    // Refetching here should only ever be a result of an explicit
    // invalidation (e.g. saving topic changes), not the tab regaining
    // focus, the component remounting on navigation, or the connection
    // coming back — otherwise NewsList's loading screen would flash every
    // time the user tabs back in or revisits the page. staleTime keeps data
    // "fresh" for a minute so mount/reconnect refetches don't fire on it;
    // queryClient.invalidateQueries still forces a refetch of active
    // observers regardless of staleTime, so the topic-save refresh path is
    // unaffected.
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })

  return {
    news: data?.pages.flatMap((page) => page.items) ?? [],
    isLoading,
    // isFetching is also true while a next page is loading; NewsList only
    // wants its full-screen loading state for a full-list refetch (e.g.
    // after a topic change), so isFetchingNextPage is excluded here and
    // exposed separately for the bottom-of-list spinner instead.
    isFetching: isFetching && !isFetchingNextPage,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  }
}
