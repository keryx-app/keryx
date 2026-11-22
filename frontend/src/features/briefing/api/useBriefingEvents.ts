import { useEffect } from 'react'

import { useRefreshBriefing } from './useRefreshBriefing'

export const BRIEFING_EVENTS_URL = '/api/briefings/subscribe'
export const RETRY_MIN_MS = 1_000
export const RETRY_MAX_MS = 30_000

/** `EventSource.CLOSED`, spelled out so tests can stub the global. */
const CLOSED = 2

/**
 * Keeps the Briefing live (KER-182). Listens on GET /briefings/subscribe
 * (same origin, cookie auth) and refreshes on `briefing.updated` and on
 * every (re)connect, which covers any event missed while disconnected.
 * The browser retries a dropped connection itself but gives up on an HTTP
 * error (say, a 502 during a deploy), so then this reconnects with backoff.
 */
export const useBriefingEvents = () => {
  const refresh = useRefreshBriefing()

  useEffect(() => {
    let source: EventSource | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let retryDelay = RETRY_MIN_MS
    let stopped = false

    const connect = () => {
      const current = new EventSource(BRIEFING_EVENTS_URL)
      source = current
      current.onopen = () => {
        retryDelay = RETRY_MIN_MS
        void refresh()
      }
      // A named event: `onmessage` would not see it.
      current.addEventListener('briefing.updated', () => {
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
  }, [refresh])
}
