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
    // focus — otherwise NewsList's loading screen would flash every time
    // the user tabs back in.
    refetchOnWindowFocus: false,
  })

  return {
    news: data?.items ?? [],
    isLoading,
    isFetching,
    isError,
  }
}
