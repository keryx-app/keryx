import { useCallback } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { reconcileBriefing } from '../utils/reconcileBriefing'
import { fetchCurrentBriefing } from './useCurrentBriefing'

// Shared by every caller (the SSE hook and the tab), so only the newest
// refresh's response is applied, wherever it was started. A dropped call's
// `takeNext` intent is kept in `takeNextPending` for the newest call to honour,
// and the newest call clears it when it finishes.
let latestRefresh = 0
let takeNextPending = false

type RefreshOptions = {
  /** Show a different briefing at once instead of holding it as next. */
  takeNext?: boolean
}

/**
 * Refetches GET /briefings/current and merges it into the cache with
 * `reconcileBriefing`. Best effort: a failure keeps what's shown, and the
 * next event or reconnect tries again.
 */
export const useRefreshBriefing = () => {
  const queryClient = useQueryClient()

  return useCallback(
    async ({ takeNext = false }: RefreshOptions = {}): Promise<void> => {
      const refreshId = ++latestRefresh
      if (takeNext) takeNextPending = true
      let latest: BriefingOut | null
      try {
        latest = await fetchCurrentBriefing()
      } catch {
        if (refreshId === latestRefresh) takeNextPending = false
        return
      }
      if (refreshId !== latestRefresh) return
      const shouldTakeNext = takeNext || takeNextPending
      takeNextPending = false

      // Read after the fetch, so an open that landed meanwhile is kept.
      const shown =
        queryClient.getQueryData<BriefingOut | null>([QueryKeys.Briefing]) ??
        null
      const { displayed, next } = reconcileBriefing(shown, latest)

      if (shouldTakeNext && next) {
        queryClient.setQueryData([QueryKeys.Briefing], next)
        queryClient.setQueryData([QueryKeys.NextBriefing], null)
        return
      }
      if (displayed !== shown) {
        queryClient.setQueryData([QueryKeys.Briefing], displayed)
      }
      queryClient.setQueryData([QueryKeys.NextBriefing], next)
    },
    [queryClient],
  )
}
