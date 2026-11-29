import { useState } from 'react'

import type { Period, TopStoriesOut, TopStoryItemOut } from '@/api/openapi'

import { useTopStories } from '../../api/queries/useTopStories'
import { useTopStoriesEvents } from '../../api/useTopStoriesEvents'
import { formatDay } from '../../utils/formatDay'
import { groupByDay } from '../../utils/groupByDay'
import { storyStatus } from '../../utils/storyStatus'
import type { TimelineEntry } from '../Timeline'

type UseTopStoriesPanelArgs = {
  period: Period
  personalized: boolean
  previousSeenAt: string | null
  timeZone?: string
}

/** The opens the reader made in one list (a period, personalized or not).
 * Null until they toggle something there, so each list starts with rank #1
 * open. */
type Expansion = { list: string; ids: Set<string> }

/** "Sat 21 Nov, 14:05" for Past 24h, "Mon 16 Nov" otherwise. */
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
  personalized: boolean,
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
  return personalized
    ? `${lead} for you since ${since}, ranked by your interests and how widely they were covered.`
    : `${lead} since ${since}, ranked by how widely they were covered.`
}

export const useTopStoriesPanel = ({
  period,
  personalized,
  previousSeenAt,
  timeZone,
}: UseTopStoriesPanelArgs) => {
  useTopStoriesEvents()
  const { topStories, isLoading, isError, refetch } = useTopStories(
    period,
    personalized,
  )
  const list = `${period}:${personalized}`
  const [expansion, setExpansion] = useState<Expansion | null>(null)

  const items = topStories?.items ?? []
  const firstId = items.find((item) => item.rank === 1)?.candidate_id
  const openIds =
    expansion?.list === list ? expansion.ids : new Set(firstId ? [firstId] : [])

  const toggle = (candidateId: string) => {
    const next = new Set(openIds)
    if (next.has(candidateId)) next.delete(candidateId)
    else next.add(candidateId)
    setExpansion({ list, ids: next })
  }

  const toEntry = (item: TopStoryItemOut): TimelineEntry => ({
    item,
    status: storyStatus(item, previousSeenAt),
  })

  // Past 24h often spans two calendar days, and day groups would break up the
  // ranking, so it is one list by rank. Longer periods group by day.
  const ranked =
    period === 'day'
      ? [...items].sort((a, b) => a.rank - b.rank).map(toEntry)
      : []
  const days =
    period === 'day'
      ? []
      : groupByDay(items, timeZone).map((group) => ({
          day: group.day,
          date: group.latest,
          entries: group.items.map(toEntry),
        }))

  return {
    isLoading,
    isError,
    retry: () => void refetch(),
    isEmpty: topStories !== null && items.length === 0,
    intro:
      topStories && items.length > 0
        ? introLine(topStories, personalized, timeZone)
        : null,
    ranked,
    days,
    items,
    isOpen: (candidateId: string) => openIds.has(candidateId),
    toggle,
  }
}
