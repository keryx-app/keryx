import { useQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { fetchStory } from '../storiesApi'

/** A story with its updates (GET /stories/{id}). Summaries written later
 * arrive through `useStoryEvents`, which refetches this query. A story that
 * doesn't exist is `isNotFound`, not an error. */
export const useStory = (storyId: string) => {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: [QueryKeys.Story, storyId],
    queryFn: () => fetchStory(storyId),
  })

  return {
    story: data ?? null,
    isLoading,
    isError,
    isNotFound: data === null,
    refetch,
  }
}
