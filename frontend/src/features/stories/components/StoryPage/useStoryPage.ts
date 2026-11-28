import { sourcesLabel } from '@/utils/storySources'

import { useStoryBookmark } from '../../api/mutations/useStoryBookmark'
import { useStory } from '../../api/queries/useStory'
import { timeAgo } from '../../utils/storyDates'

type UseStoryPageArgs = { storyId: string }

export const useStoryPage = ({ storyId }: UseStoryPageArgs) => {
  const { story, isLoading, isError, isNotFound, refetch } = useStory(storyId)
  const { toggleBookmark } = useStoryBookmark(storyId)

  const updates = story?.updates ?? []
  const latest = updates.at(-1)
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
    // A single-update story has nothing to jump to.
    jumpHref: latest && updates.length > 1 ? `#update-${latest.id}` : null,
    toggleBookmark,
  }
}
