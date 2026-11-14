import { useEffect, useRef, useState } from 'react'

import { useCurrentBriefing } from '../../api/useCurrentBriefing'
import { useOpenBriefing } from '../../api/useOpenBriefing'
import {
  formatSince,
  formatWeekday,
  groupIntoTiers,
  isExpandable,
} from '../../utils/briefingView'

export type BriefingPageStatus = 'loading' | 'error' | 'empty' | 'ready'

export const useBriefingPage = () => {
  const { briefing, isLoading, isError } = useCurrentBriefing()
  const { openBriefing } = useOpenBriefing()

  // null until the reader expands or collapses something: until then the
  // lead tier is open (design variant C).
  const [openIds, setOpenIds] = useState<Set<string> | null>(null)
  const openedBriefingId = useRef<string | null>(null)

  useEffect(() => {
    if (
      briefing &&
      briefing.opened_at === null &&
      openedBriefingId.current !== briefing.id
    ) {
      openedBriefingId.current = briefing.id
      openBriefing(briefing.id)
    }
  }, [briefing, openBriefing])

  const items = briefing?.items ?? []
  const leadIds = new Set(
    items
      .filter((item) => item.tier === 'lead')
      .map((item) => item.candidate_id),
  )
  const open = openIds ?? leadIds
  const expandableIds = items
    .filter(isExpandable)
    .map((item) => item.candidate_id)
  const allExpanded =
    expandableIds.length > 0 && expandableIds.every((id) => open.has(id))

  const toggleItem = (candidateId: string) => {
    setOpenIds((previous) => {
      const next = new Set(previous ?? leadIds)
      if (next.has(candidateId)) next.delete(candidateId)
      else next.add(candidateId)
      return next
    })
  }

  const toggleAll = () => {
    setOpenIds(allExpanded ? new Set() : new Set([...open, ...expandableIds]))
  }

  const status = (): BriefingPageStatus => {
    if (isLoading) return 'loading'
    if (isError) return 'error'
    if (items.length === 0) return 'empty'
    return 'ready'
  }

  return {
    status: status(),
    since: briefing ? formatSince(briefing.window_start) : null,
    sinceWeekday: briefing ? formatWeekday(briefing.window_start) : null,
    tiers: groupIntoTiers(items),
    storyCount: items.length,
    newCount: items.filter((item) => item.is_new).length,
    remainingCount: briefing?.remaining_count ?? 0,
    isOpen: (candidateId: string) => open.has(candidateId),
    toggleItem,
    toggleAll,
    canExpand: expandableIds.length > 0,
    allExpanded,
  }
}
