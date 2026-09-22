import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'

import type { SummaryOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { summaryApi } from '../../api/summaryApi'

const isNotFound = (error: unknown): boolean =>
  axios.isAxiosError(error) && error.response?.status === 404

export const useSummaryCard = () => {
  const queryClient = useQueryClient()

  const {
    data: summary,
    isLoading,
    isError,
  } = useQuery({
    queryKey: [QueryKeys.Summary],
    queryFn: async (): Promise<SummaryOut | null> => {
      try {
        const response = await summaryApi.getLatestSummary()
        return response.data
      } catch (error) {
        if (isNotFound(error)) return null
        throw error
      }
    },
  })

  const { mutate: mutateGenerate, isPending: isTriggering } = useMutation({
    mutationFn: async (): Promise<SummaryOut> => {
      const response = await summaryApi.createSummary()
      return response.data
    },
    onSuccess: (created) => {
      queryClient.setQueryData([QueryKeys.Summary], created)
    },
  })

  return {
    summary: summary ?? null,
    isLoading,
    isError,
    isTriggering,
    generate: () => mutateGenerate(),
  }
}
