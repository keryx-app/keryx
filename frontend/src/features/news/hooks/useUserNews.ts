import { useQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../api/newsApi'

export const useUserNews = () => {
  const { data, isLoading, isFetching, isError } = useQuery({
    queryKey: [QueryKeys.News],
    queryFn: async () => {
      const response = await newsApi.listNews()
      return response.data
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
    news: data?.items ?? [],
    isLoading,
    isFetching,
    isError,
  }
}
