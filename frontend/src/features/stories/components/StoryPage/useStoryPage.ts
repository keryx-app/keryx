import { useEffect } from 'react'

import { useStoryBookmark } from '@/hooks/useStoryBookmark'
import { storyShareUrl } from '@/utils/shareUrl'
import { sourcesLabel } from '@/utils/storySources'

import { useArticleBookmark } from '../../api/mutations/useArticleBookmark'
import { useMarkStorySeen } from '../../api/mutations/useMarkStorySeen'
import { useStory } from '../../api/queries/useStory'
import { useStoryEvents } from '../../api/useStoryEvents'
import { timeAgo } from '../../utils/storyDates'

type UseStoryPageArgs = { storyId: string }

export const useStoryPage = ({ storyId }: UseStoryPageArgs) => {
  const { story, isLoading, isError, isNotFound, refetch } = useStory(storyId)
  const { toggleBookmark } = useArticleBookmark(storyId)
  const saved = story?.bookmarked ?? false
  const { isBookmarked: isStorySaved, toggleBookmark: toggleStorySaved } =
    useStoryBookmark({ storyId, bookmarked: saved })
  useMarkStorySeen(storyId, saved)
  useStoryEvents(storyId)

  // The API lists updates oldest first; the page shows the newest on top.
  const updates = [...(story?.updates ?? [])].reverse()

  // A link to one update (`#update-<id>`, from Top stories) lands before the
  // story has loaded, so scroll to it once it's on the page.
  const loadedId = story?.id
  useEffect(() => {
    const hash = window.location.hash.slice(1)
    if (!loadedId || !hash.startsWith('update-')) return
    document.getElementById(hash)?.scrollIntoView({ block: 'start' })
  }, [loadedId])
  const latest = updates.at(0)
  const meta = story
    ? [
        `${story.update_count} ${story.update_count === 1 ? 'update' : 'updates'}`,
        sourcesLabel(story.publisher_count),
        story.latest_entry_at &&
          `Last update ${timeAgo(story.latest_entry_at)}`,
      ]
        .filter(Boolean)
        .join(' · ')
    : null

  return {
    story,
    isLoading,
    isError,
    isNotFound,
    retry: () => void refetch(),
    meta,
    updates,
    latestId: latest?.id ?? null,
    toggleBookmark,
    isStorySaved,
    toggleStorySaved,
    shareUrl: storyShareUrl(storyId),
  }
}
