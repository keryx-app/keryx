import { useCallback } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { reconcileBriefing } from '../utils/reconcileBriefing'
import { fetchCurrentBriefing } from './useCurrentBriefing'

// Shared by every caller (the SSE hook and the tab), so only the newest
// refresh's response is applied, wherever it was started.
let latestRefresh = 0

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
      let latest: BriefingOut | null
      try {
        latest = await fetchCurrentBriefing()
      } catch {
        return
      }
      if (refreshId !== latestRefresh) return

      // Read after the fetch, so an open that landed meanwhile is kept.
      const shown =
        queryClient.getQueryData<BriefingOut | null>([QueryKeys.Briefing]) ??
        null
      const { displayed, next } = reconcileBriefing(shown, latest)

      if (takeNext && next) {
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
