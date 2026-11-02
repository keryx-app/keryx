import { useEffect, useRef } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { LatestSummaryOut, SummaryOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { summaryApi } from '../../api/summaryApi'
import { useLatestSummary } from '../../hooks/useLatestSummary'

export const useSummaryCard = () => {
  const queryClient = useQueryClient()
  const eventSourceRef = useRef<EventSource | null>(null)

  const { summary, quota, isLoading, isError } = useLatestSummary()

  const { mutate: mutateGenerate, isPending: isTriggering } = useMutation({
    mutationFn: async (): Promise<SummaryOut> => {
      const response = await summaryApi.createSummary()
      return response.data
    },
    onSuccess: (created) => {
      queryClient.setQueryData<LatestSummaryOut>(
        [QueryKeys.Summary],
        (current) => (current ? { ...current, summary: created } : current),
      )
    },
    // Success uses up a generation, and a 429 means the cached quota was
    // stale -- either way, refetch so the quota shown is the server's.
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: [QueryKeys.Summary] })
    },
  })

  const status = summary?.status

  useEffect(() => {
    if (status !== 'pending') {
      eventSourceRef.current?.close()
      eventSourceRef.current = null
      return
    }

    // Same-origin (reached through the existing `/api` proxy/routing every
    // other API call already uses), cookie-authenticated -- EventSource
    // sends cookies automatically for same-origin requests, so no token or
    // Authorization header is needed here.
    const eventSource = new EventSource('/api/summaries/subscribe')
    // Refetch on any message, and on (re)open -- the latter is a safety
    // net against a message missed during a drop (server restart, network
    // blip) reconnecting.
    const refetch = () => {
      queryClient.invalidateQueries({ queryKey: [QueryKeys.Summary] })
    }
    eventSource.onmessage = refetch
    eventSource.onopen = refetch
    eventSourceRef.current = eventSource

    return () => {
      eventSource.close()
      eventSourceRef.current = null
    }
  }, [status, queryClient])

  return {
    summary,
    quota,
    isLoading,
    isError,
    isTriggering,
    generate: () => mutateGenerate(),
  }
}
