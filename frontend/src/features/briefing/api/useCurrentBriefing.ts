import { useQuery } from '@tanstack/react-query'
import { isAxiosError } from 'axios'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { briefingsApi } from './briefingsApi'

/**
 * The reader's briefing (GET /briefings/current), or `null` when they have
 * none yet (404). It never goes stale and isn't refetched on focus or
 * reconnect: the order must not change while someone reads it. Live updates
 * (KER-182) refresh it explicitly.
 */
export const useCurrentBriefing = () => {
  const { data, isLoading, isError } = useQuery({
    queryKey: [QueryKeys.Briefing],
    queryFn: async (): Promise<BriefingOut | null> => {
      try {
        const response = await briefingsApi.getCurrentBriefing()
        return response.data
      } catch (error) {
        if (isAxiosError(error) && error.response?.status === 404) return null
        throw error
      }
    },
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })

  return { briefing: data ?? null, isLoading, isError }
}
