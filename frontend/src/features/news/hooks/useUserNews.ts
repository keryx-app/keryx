import { useQuery } from '@tanstack/react-query'

import { newsApi } from '../api/newsApi'

export const useUserNews = () => {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['news'],
    queryFn: async () => {
      const response = await newsApi.getNewsNewsGet()
      return response.data
    },
  })

  return {
    news: data?.items ?? [],
    isLoading,
    isError,
  }
}
