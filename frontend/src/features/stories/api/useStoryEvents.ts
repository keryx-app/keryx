import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

export const storyEventsUrl = (storyId: string) =>
  `/api/stories/${encodeURIComponent(storyId)}/subscribe`
export const RETRY_MIN_MS = 1_000
export const RETRY_MAX_MS = 30_000

/** `EventSource.CLOSED`, spelled out so tests can stub the global. */
const CLOSED = 2

/**
 * Keeps a story page live (KER-233). Listens on GET /stories/{id}/subscribe
 * (same origin, cookie auth) and refetches the story on `story.updated`
 * (an update got its summary) and on every (re)connect, which covers any
 * event missed while disconnected. The browser retries a dropped
 * connection itself but gives up on an HTTP error, so then this reconnects
 * with backoff, like `useTopStoriesEvents`.
 */
export const useStoryEvents = (storyId: string) => {
  const queryClient = useQueryClient()

  useEffect(() => {
    const refresh = () =>
      queryClient.invalidateQueries({ queryKey: [QueryKeys.Story, storyId] })
    let source: EventSource | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let retryDelay = RETRY_MIN_MS
    let stopped = false

    const connect = () => {
      const current = new EventSource(storyEventsUrl(storyId))
      source = current
      current.onopen = () => {
        retryDelay = RETRY_MIN_MS
        void refresh()
      }
      // A named event: `onmessage` would not see it.
      current.addEventListener('story.updated', () => {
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
  }, [queryClient, storyId])
}
