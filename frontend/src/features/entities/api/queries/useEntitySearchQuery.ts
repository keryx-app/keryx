import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { entitiesApi } from '@/features/entities/api/entitiesApi'
import { QueryKeys } from '@/lib/query-keys'

type UseEntitySearchQueryOptions = {
  q: string
  /** The API rejects q shorter than 2 characters, so callers gate on it. */
  enabled: boolean
}

// Up to 10 entities whose name starts with q, most-covered first
// (GET /entities?q=). Keeps the last results while the next ones load, so
// the suggestions don't flicker as the reader types.
export const useEntitySearchQuery = ({
  q,
  enabled,
}: UseEntitySearchQueryOptions) =>
  useQuery({
    queryKey: [QueryKeys.EntitySearch, q],
    queryFn: async () => {
      const response = await entitiesApi.searchEntities(q)
      return response.data.entities
    },
    enabled,
    placeholderData: keepPreviousData,
  })
