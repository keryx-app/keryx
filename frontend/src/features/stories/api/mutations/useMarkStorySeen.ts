import { useEffect } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { storiesApi } from '@/api/stories'
import { QueryKeys } from '@/lib/query-keys'

/**
 * Records that the reader opened a story they saved
 * (POST /stories/{id}/bookmarks/seen), which clears its Updated marker in
 * Bookmarked (KER-245). Runs once each time the page opens a saved story,
 * and again when the reader saves it on the page. SSE refetches don't
 * re-run it: they leave `storyId` and `saved` as they were. The saved list
 * is marked stale so the marker clears there too. Best effort: a failure
 * only leaves the marker in place.
 */
export const useMarkStorySeen = (storyId: string, saved: boolean) => {
  const queryClient = useQueryClient()
  const { mutate } = useMutation({
    mutationFn: () => storiesApi.createStoryBookmarkSeen(storyId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: [QueryKeys.StoryBookmarks] }),
  })

  useEffect(() => {
    if (saved) mutate()
  }, [storyId, saved, mutate])
}
