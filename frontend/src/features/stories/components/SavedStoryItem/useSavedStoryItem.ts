import type { SavedStoryOut } from '@/api/openapi'
import { useStoryBookmark } from '@/hooks/useStoryBookmark'

import { timeAgo } from '../../utils/storyDates'

type UseSavedStoryItemArgs = { story: SavedStoryOut }

export const useSavedStoryItem = ({ story }: UseSavedStoryItemArgs) => {
  // Every row is saved; unsaving drops it from the list at once.
  const { isBookmarked, toggleBookmark } = useStoryBookmark({
    storyId: story.id,
    bookmarked: true,
  })
  const updates = `${story.update_count} ${story.update_count === 1 ? 'update' : 'updates'}`

  return {
    // The latest headline only adds something when it isn't the title.
    headline:
      story.latest_headline !== story.title ? story.latest_headline : null,
    meta: `${updates} · Last update ${timeAgo(story.latest_entry_at)}`,
    isUpdated: story.has_new_update,
    isBookmarked,
    toggleBookmark,
  }
}
