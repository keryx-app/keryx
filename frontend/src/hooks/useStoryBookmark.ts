import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData, QueryKey } from '@tanstack/react-query'
import { isAxiosError } from 'axios'

import type {
  PaginatedSavedStoriesOut,
  StoryPageOut,
  TopStoriesOut,
} from '@/api/openapi'
import { storiesApi } from '@/api/stories'
import { QueryKeys } from '@/lib/query-keys'
import {
  countStoryInSavedStories,
  patchStoryPageBookmark,
  patchTopStoriesBookmark,
  removeStoryFromSavedStories,
} from '@/utils/storyBookmarkCache'

type UseStoryBookmarkArgs = {
  storyId: string
  bookmarked: boolean
}

type SavedStoriesCache = InfiniteData<PaginatedSavedStoriesOut>

// Top stories are cached per [QueryKeys.TopStories, period, personalized];
// filters match by prefix, so these reach every cached variant.
const TOP_STORIES_FILTERS = { queryKey: [QueryKeys.TopStories] }
const SAVED_STORIES_FILTERS = { queryKey: [QueryKeys.StoryBookmarks] }

/**
 * Saves or unsaves a story (KER-244). The story page, every cached Top
 * stories list and the saved stories list change at once and roll back if
 * the request fails. Afterwards Top stories refetch, since saved stories
 * rank higher there, and so do the saved stories, which only the server
 * can order. A 404 means the story is gone, so its page refetches too and
 * shows that. Shared because the story page and Top stories are different
 * features.
 */
export const useStoryBookmark = ({
  storyId,
  bookmarked,
}: UseStoryBookmarkArgs) => {
  const queryClient = useQueryClient()
  const storyKey = [QueryKeys.Story, storyId]

  const { mutate } = useMutation({
    mutationFn: async (nextBookmarked: boolean): Promise<void> => {
      if (nextBookmarked) {
        await storiesApi.createStoryBookmark(storyId)
      } else {
        await storiesApi.deleteStoryBookmark(storyId)
      }
    },
    onMutate: async (nextBookmarked: boolean) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: storyKey }),
        queryClient.cancelQueries(TOP_STORIES_FILTERS),
        queryClient.cancelQueries(SAVED_STORIES_FILTERS),
      ])
      const previous: [QueryKey, unknown][] = [
        [storyKey, queryClient.getQueryData(storyKey)],
        ...queryClient.getQueriesData(TOP_STORIES_FILTERS),
        ...queryClient.getQueriesData(SAVED_STORIES_FILTERS),
      ]
      queryClient.setQueryData<StoryPageOut | null>(
        storyKey,
        (story) => story && patchStoryPageBookmark(story, nextBookmarked),
      )
      queryClient.setQueriesData<TopStoriesOut>(
        TOP_STORIES_FILTERS,
        (data) =>
          data && patchTopStoriesBookmark(data, storyId, nextBookmarked),
      )
      queryClient.setQueriesData<SavedStoriesCache>(
        SAVED_STORIES_FILTERS,
        (data) =>
          data &&
          (nextBookmarked
            ? countStoryInSavedStories(data, storyId)
            : removeStoryFromSavedStories(data, storyId)),
      )
      return { previous }
    },
    onError: (error, _nextBookmarked, context) => {
      context?.previous.forEach(([queryKey, data]) => {
        queryClient.setQueryData(queryKey, data)
      })
      if (isAxiosError(error) && error.response?.status === 404) {
        void queryClient.invalidateQueries({ queryKey: storyKey })
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries(TOP_STORIES_FILTERS)
      void queryClient.invalidateQueries(SAVED_STORIES_FILTERS)
    },
  })

  return {
    isBookmarked: bookmarked,
    toggleBookmark: () => mutate(!bookmarked),
  }
}
