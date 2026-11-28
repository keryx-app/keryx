import { useQuery } from '@tanstack/react-query'

import type { StoryPageOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { fetchStory } from '../storiesApi'

/** How often the page refetches while an update's summary is being
 * written (the server asks for it on the first request). */
export const PENDING_SUMMARY_POLL_MS = 4000

const hasPendingSummary = (story: StoryPageOut | null | undefined): boolean =>
  story?.updates.some((update) => update.summary_pending) ?? false

/** A story with its updates (GET /stories/{id}). Polls while any summary
 * is pending. A story that doesn't exist is `isNotFound`, not an error. */
export const useStory = (storyId: string) => {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: [QueryKeys.Story, storyId],
    queryFn: () => fetchStory(storyId),
    refetchInterval: (query) =>
      hasPendingSummary(query.state.data) ? PENDING_SUMMARY_POLL_MS : false,
  })

  return {
    story: data ?? null,
    isLoading,
    isError,
    isNotFound: data === null,
    refetch,
  }
}
