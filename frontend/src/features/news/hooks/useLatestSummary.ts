import { useQuery } from '@tanstack/react-query'

import type { LatestSummaryOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { summaryApi } from '../api/summaryApi'

export const useLatestSummary = () => {
  const { data, isLoading, isError } = useQuery({
    queryKey: [QueryKeys.Summary],
    queryFn: async (): Promise<LatestSummaryOut> => {
      const response = await summaryApi.getLatestSummary()
      return response.data
    },
  })

  return {
    summary: data?.summary ?? null,
    quota: data?.quota ?? null,
    isLoading,
    isError,
  }
}
