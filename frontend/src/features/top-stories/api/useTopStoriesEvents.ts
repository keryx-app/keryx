import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

export const TOP_STORIES_EVENTS_URL = '/api/top-stories/subscribe'
export const RETRY_MIN_MS = 1_000
export const RETRY_MAX_MS = 30_000

/** `EventSource.CLOSED`, spelled out so tests can stub the global. */
const CLOSED = 2

/**
 * Keeps Top stories live (KER-236). Listens on GET /top-stories/subscribe
 * (same origin, cookie auth) and refetches every Top stories list on
 * `top_stories.updated` (story updates got their summaries) and on every
 * (re)connect, which covers any event missed while disconnected. The
 * browser retries a dropped connection itself but gives up on an HTTP
 * error, so then this reconnects with backoff, like `useStoryEvents`.
 */
export const useTopStoriesEvents = () => {
  const queryClient = useQueryClient()

  useEffect(() => {
    const refresh = () =>
      queryClient.invalidateQueries({ queryKey: [QueryKeys.TopStories] })
    let source: EventSource | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let retryDelay = RETRY_MIN_MS
    let stopped = false

    const connect = () => {
      const current = new EventSource(TOP_STORIES_EVENTS_URL)
      source = current
      current.onopen = () => {
        retryDelay = RETRY_MIN_MS
        void refresh()
      }
      // A named event: `onmessage` would not see it.
      current.addEventListener('top_stories.updated', () => {
        void refresh()
      })
      current.onerror = () => {
        if (stopped || current.readyState !== CLOSED) return
        current.close()
        retryTimer = setTimeout(connect, retryDelay)
        retryDelay = Math.min(retryDelay * 2, RETRY_MAX_MS)
      }
    }

    connect()

    return () => {
      stopped = true
      clearTimeout(retryTimer)
      source?.close()
    }
  }, [queryClient])
}
