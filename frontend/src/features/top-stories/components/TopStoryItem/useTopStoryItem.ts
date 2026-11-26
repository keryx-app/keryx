import { useState } from 'react'

import type { TopStoryItemOut } from '@/api/openapi'
import { useTrackExpand } from '@/hooks/useTrackExpand'
import { useTrackOpen } from '@/hooks/useTrackOpen'
import { publisherLinks, sourcesLabel } from '@/utils/storySources'

import { matchedLabel } from '../../utils/matchedLabel'

type UseTopStoryItemArgs = {
  item: TopStoryItemOut
  isOpen: boolean
  onToggle: () => void
}

/** Ranks 1 to 3 get the Briefing Lead headline size. */
const LEAD_RANKS = 3

export const useTopStoryItem = ({
  item,
  isOpen,
  onToggle,
}: UseTopStoryItemArgs) => {
  const [showSources, setShowSources] = useState(false)
  const { openLinkProps } = useTrackOpen('top_stories')
  const { trackExpand } = useTrackExpand('top_stories')
  const sources = sourcesLabel(item.publisher_count)
  const matched = matchedLabel(item.matched)

  return {
    title: item.headline ?? item.title,
    isLead: item.rank <= LEAD_RANKS,
    publisherLinks: publisherLinks(item),
    sourcesLabel: sources,
    matchedLine: matched ? `${matched} · ${sources}` : sources,
    toggle: () => {
      if (!isOpen) trackExpand(item.candidate_id)
      onToggle()
    },
    showSources,
    toggleSources: () => setShowSources((shown) => !shown),
    openLinkProps,
  }
}
