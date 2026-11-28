import { useState } from 'react'

import type { StoryPageUpdateOut } from '@/api/openapi'
import { sourcesLabel } from '@/utils/storySources'

import { dayLabel, timeLabel } from '../../utils/storyDates'

/** Articles shown before "Show N more sources". */
export const VISIBLE_ARTICLES = 3

type UseStoryUpdateItemArgs = {
  update: StoryPageUpdateOut
  timeZone?: string
}

export const useStoryUpdateItem = ({
  update,
  timeZone,
}: UseStoryUpdateItemArgs) => {
  const [showAll, setShowAll] = useState(false)
  const hidden = Math.max(0, update.articles.length - VISIBLE_ARTICLES)

  return {
    day: dayLabel(update.first_entry_at, timeZone),
    time: timeLabel(update.first_entry_at, new Date(), timeZone),
    sources: sourcesLabel(update.articles.length),
    articles: showAll
      ? update.articles
      : update.articles.slice(0, VISIBLE_ARTICLES),
    moreLabel:
      hidden > 0 && !showAll
        ? `Show ${hidden} more ${hidden === 1 ? 'source' : 'sources'}`
        : null,
    showMore: () => setShowAll(true),
  }
}
