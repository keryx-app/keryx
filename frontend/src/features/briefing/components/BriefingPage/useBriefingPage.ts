import { useEffect, useRef, useState } from 'react'

import { useTrackExpand } from '@/hooks/useTrackExpand'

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
  const { trackExpand } = useTrackExpand('briefing')

  // null until the reader expands or collapses something in this briefing:
  // until then the lead tier is open (design variant C). Keyed by briefing
  // id so a newly shown briefing (KER-182) starts fresh.
  const [expansion, setExpansion] = useState<{
    briefingId: string
    ids: Set<string>
  } | null>(null)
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
  const briefingId = briefing?.id ?? null
  const openIds =
    expansion !== null && expansion.briefingId === briefingId
      ? expansion.ids
      : null
  const open = openIds ?? leadIds
  const expandableIds = items
    .filter(isExpandable)
    .map((item) => item.candidate_id)
  const allExpanded =
    expandableIds.length > 0 && expandableIds.every((id) => open.has(id))

  // Only a reader's own expand of one story counts: not the lead's default
  // open state, not a collapse, and not Expand all (KER-198).
  const toggleItem = (candidateId: string) => {
    if (briefingId === null) return
    const next = new Set(open)
    if (next.has(candidateId)) {
      next.delete(candidateId)
    } else {
      next.add(candidateId)
      trackExpand(candidateId)
    }
    setExpansion({ briefingId, ids: next })
  }

  const toggleAll = () => {
    if (briefingId === null) return
    setExpansion({
      briefingId,
      ids: allExpanded ? new Set() : new Set([...open, ...expandableIds]),
    })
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
