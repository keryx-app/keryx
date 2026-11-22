import { skipToken, useQuery } from '@tanstack/react-query'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

/**
 * The briefing waiting behind the Briefing tab badge, or `null`. It's never
 * fetched: `useRefreshBriefing` writes it when the server starts serving a
 * different briefing than the one on screen.
 */
export const useNextBriefing = (): BriefingOut | null => {
  const { data } = useQuery<BriefingOut | null>({
    queryKey: [QueryKeys.NextBriefing],
    queryFn: skipToken,
    staleTime: Infinity,
  })
  return data ?? null
}
