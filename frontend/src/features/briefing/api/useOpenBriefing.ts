import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { briefingsApi } from './briefingsApi'

/**
 * Marks a briefing opened (POST /briefings/{id}/open, idempotent) and records
 * `opened_at` in the cached briefing, without refetching it.
 *
 * `opened_at` is set optimistically, so a refresh that lands while the request
 * is in flight (or after it failed) only fills text in and never reorders the
 * briefing being read. It isn't rolled back on error: the server keeps serving
 * the same id, and the order must hold either way.
 */
export const useOpenBriefing = () => {
  const queryClient = useQueryClient()

  const { mutate } = useMutation({
    mutationFn: async (briefingId: string) => {
      const response = await briefingsApi.openBriefing(briefingId)
      return response.data
    },
    onMutate: (briefingId) => {
      const openedAt = new Date().toISOString()
      queryClient.setQueryData<BriefingOut | null>(
        [QueryKeys.Briefing],
        (data) =>
          data && data.id === briefingId && data.opened_at === null
            ? { ...data, opened_at: openedAt }
            : data,
      )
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
