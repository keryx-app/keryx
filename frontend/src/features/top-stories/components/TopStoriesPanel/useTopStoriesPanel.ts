import { useState } from 'react'

import type { Period, TopStoriesOut } from '@/api/openapi'

import { useTopStories } from '../../api/queries/useTopStories'
import { formatDay } from '../../utils/formatDay'
import { groupByDay } from '../../utils/groupByDay'
import { storyStatus } from '../../utils/storyStatus'
import type { TimelineEntry } from '../TimelineDay'

type UseTopStoriesPanelArgs = {
  period: Period
  previousSeenAt: string | null
  timeZone?: string
}

/** The opens the reader made in one period. Null until they toggle
 * something there, so the period starts with rank #1 open. */
type Expansion = { period: Period; ids: Set<string> }

/** "Sat 21 Nov, 14:05" for Past day, "Mon 16 Nov" otherwise. */
const formatWindowStart = (
  iso: string,
  period: Period,
  timeZone?: string,
): string => {
  const day = formatDay(iso, timeZone)
  if (period !== 'day') return day
  const time = new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone,
  }).format(new Date(iso))
  return `${day}, ${time}`
}

export const introLine = (
  topStories: TopStoriesOut,
  timeZone?: string,
): string => {
  const count = topStories.items.length
  const since = formatWindowStart(
    topStories.window_start,
    topStories.period,
    timeZone,
  )
  const lead =
    count === 1 ? 'The biggest story' : `The ${count} biggest stories`
  return `${lead} for you since ${since}, ranked by your interests and how widely they were covered.`
}

export const useTopStoriesPanel = ({
  period,
  previousSeenAt,
  timeZone,
}: UseTopStoriesPanelArgs) => {
  const { topStories, isLoading, isError, refetch } = useTopStories(period)
  const [expansion, setExpansion] = useState<Expansion | null>(null)

  const items = topStories?.items ?? []
  const firstId = items.find((item) => item.rank === 1)?.candidate_id
  const openIds =
    expansion?.period === period
      ? expansion.ids
      : new Set(firstId ? [firstId] : [])

  const toggle = (candidateId: string) => {
    const next = new Set(openIds)
    if (next.has(candidateId)) next.delete(candidateId)
    else next.add(candidateId)
    setExpansion({ period, ids: next })
  }

  const days = groupByDay(items, timeZone).map((group) => ({
    day: group.day,
    date: group.latest,
    entries: group.items.map((item): TimelineEntry => ({
      item,
      status: storyStatus(item, previousSeenAt),
    })),
  }))

  return {
    isLoading,
    isError,
    retry: () => void refetch(),
    isEmpty: topStories !== null && items.length === 0,
    intro:
      topStories && items.length > 0 ? introLine(topStories, timeZone) : null,
    days,
    items,
    isOpen: (candidateId: string) => openIds.has(candidateId),
    toggle,
  }
}
