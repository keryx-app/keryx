import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'

import type { SummaryOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { summaryApi } from '../../api/summaryApi'

const isNotFound = (error: unknown): boolean =>
  axios.isAxiosError(error) && error.response?.status === 404

export const useSummaryCard = () => {
  const queryClient = useQueryClient()
  const eventSourceRef = useRef<EventSource | null>(null)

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
    summary: summary ?? null,
    isLoading,
    isError,
    isTriggering,
    generate: () => mutateGenerate(),
  }
}
