import { useState } from 'react'

import type { TopStoryItemOut } from '@/api/openapi'
import { useStoryBookmark } from '@/hooks/useStoryBookmark'
import { useTrackExpand } from '@/hooks/useTrackExpand'
import { useTrackOpen } from '@/hooks/useTrackOpen'
import { storyShareUrl } from '@/utils/shareUrl'
import { publisherLinks, sourcesLabel } from '@/utils/storySources'

import { matchedLabel } from '../../utils/matchedLabel'
import { isNewSince } from '../../utils/storyStatus'

type UseTopStoryItemArgs = {
  item: TopStoryItemOut
  isOpen: boolean
  onToggle: () => void
  previousSeenAt: string | null
}

const dayLabel = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
})

/** The story's updates inside the period, newest first (KER-289), for the
 * mini-timeline. The API lists them oldest first. Only the newest carries
 * its summary. */
const timelineRows = (item: TopStoryItemOut, previousSeenAt: string | null) =>
  [...item.period_updates].reverse().map((update, index) => ({
    id: update.id,
    headline: update.headline,
    date: update.date,
    meta: `${dayLabel.format(new Date(update.date))} · ${sourcesLabel(update.publisher_count)}`,
    isNew: isNewSince(update.date, previousSeenAt),
    summary: index === 0 ? update.summary : null,
  }))

export const useTopStoryItem = ({
  item,
  isOpen,
  onToggle,
  previousSeenAt,
}: UseTopStoryItemArgs) => {
  const [showSources, setShowSources] = useState(false)
  const { openLinkProps } = useTrackOpen('top_stories')
  const { trackExpand } = useTrackExpand('top_stories')
  const { isBookmarked: isSaved, toggleBookmark: toggleSaved } =
    useStoryBookmark({ storyId: item.story_id, bookmarked: item.bookmarked })
  const sources = sourcesLabel(item.publisher_count)
  const matched = matchedLabel(item.matched)

  // A story with several updates is titled by the story and shows its
  // updates; a single-update story looks as it always did.
  const isStory = item.update_count > 1

  return {
    title: isStory ? item.title : (item.headline ?? item.title),
    isStory,
    timeline: isStory ? timelineRows(item, previousSeenAt) : [],
    // Every update of the story, not only those in the period.
    updateCountLabel: isStory ? `${item.update_count} updates` : null,
    storyId: item.story_id,
    shareUrl: storyShareUrl(item.story_id),
    marker:
      isStory && item.earlier_updates.length > 0
        ? {
            storyId: item.story_id,
            title: item.title,
            updateCount: item.update_count,
            earlierUpdates: item.earlier_updates,
            shownUpdateCount: item.period_updates.length,
          }
        : null,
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
    isSaved,
    saveLabel: isSaved ? 'Remove story bookmark' : 'Bookmark story',
    toggleSaved,
  }
}
