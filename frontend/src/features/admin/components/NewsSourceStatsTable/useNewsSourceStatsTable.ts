import { useQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { adminApi } from '../../api/adminApi'

export const useNewsSourceStatsTable = () => {
  const { data, isLoading, isError } = useQuery({
    queryKey: [QueryKeys.AdminNewsSources],
    queryFn: async () => {
      const response = await adminApi.adminListNewsSources()
      return response.data
    },
    refetchOnWindowFocus: false,
  })

  return {
    newsSources: data?.news_sources ?? [],
    isLoading,
    isError,
  }
}
