import { useQueryClient } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { useCurrentBriefing } from '../api/useCurrentBriefing'
import { useNextBriefing } from '../api/useNextBriefing'
import { useRefreshBriefing } from '../api/useRefreshBriefing'

/**
 * The Briefing tab's badge and tap (KER-182). The badge counts the stories
 * waiting in the next briefing. Tapping the tab while it shows swaps that
 * briefing in (then refreshes it, since it's a snapshot), and
 * `useBriefingPage` then opens it.
 */
export const useBriefingTab = () => {
  const queryClient = useQueryClient()
  const { briefing } = useCurrentBriefing()
  const next = useNextBriefing()
  const refresh = useRefreshBriefing()

  const badge = next ? next.items.length : (briefing?.new_count ?? 0)

  const showNextBriefing = () => {
    if (badge === 0) return
    if (next) {
      queryClient.setQueryData([QueryKeys.Briefing], next)
      queryClient.setQueryData([QueryKeys.NextBriefing], null)
      // The held briefing is a snapshot from when it arrived: refresh it.
      void refresh()
      return
    }
    void refresh({ takeNext: true })
  }

  return { badge, showNextBriefing }
}
