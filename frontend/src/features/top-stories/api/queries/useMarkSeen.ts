import { useQuery } from '@tanstack/react-query'

import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

export const markNewsSeen = async (): Promise<string | null> => {
  const response = await usersApi.markNewsSeen()
  return response.data.previous_seen_at ?? null
}

/**
 * Stamps the reader's visit to News (POST /users/me/seen) once per page load
 * and keeps the previous visit for the rest of the page's life, so Top
 * stories' New and Updated markers stay put while the reader switches tabs
 * or periods. A query, not a mutation: its result is cached for good and
 * never refetched, so remounts don't stamp again. A reload starts a new
 * page and stamps again, which is what clears the markers.
 *
 * `previousSeenAt` is null for a first-time reader, and while loading.
 */
export const useMarkSeen = () => {
  const { data, isLoading } = useQuery({
    queryKey: [QueryKeys.Seen],
    queryFn: markNewsSeen,
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
    refetchOnMount: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })

  return { previousSeenAt: data ?? null, isLoading }
}
