import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { briefingsApi } from './briefingsApi'

/**
 * Marks a briefing opened (POST /briefings/{id}/open, idempotent) and records
 * `opened_at` in the cached briefing, without refetching it.
 */
export const useOpenBriefing = () => {
  const queryClient = useQueryClient()

  const { mutate } = useMutation({
    mutationFn: async (briefingId: string) => {
      const response = await briefingsApi.openBriefing(briefingId)
      return response.data
    },
    onSuccess: (opened) => {
      queryClient.setQueryData<BriefingOut | null>(
        [QueryKeys.Briefing],
        (data) =>
          data && data.id === opened.id
            ? { ...data, opened_at: opened.opened_at }
            : data,
      )
    },
  })

  return { openBriefing: mutate }
}
