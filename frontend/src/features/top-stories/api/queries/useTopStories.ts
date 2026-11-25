import { useQuery } from '@tanstack/react-query'

import type { Period, TopStoriesOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { topStoriesApi } from '../topStoriesApi'

/** How long a period's ranking is reused before refetching. Rankings only
 * move when news is ingested (every 30 minutes), so a few minutes is safe. */
export const TOP_STORIES_STALE_TIME_MS = 5 * 60 * 1000

export const fetchTopStories = async (
  period: Period,
): Promise<TopStoriesOut> => {
  const response = await topStoriesApi.listTopStories(period)
  return response.data
}

/** The reader's ranked top stories for `period` (GET /top-stories). */
export const useTopStories = (period: Period) => {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: [QueryKeys.TopStories, period],
    queryFn: () => fetchTopStories(period),
    staleTime: TOP_STORIES_STALE_TIME_MS,
  })

  return { topStories: data ?? null, isLoading, isError, refetch }
}
