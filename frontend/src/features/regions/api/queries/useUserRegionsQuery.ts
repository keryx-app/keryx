import { useQuery } from '@tanstack/react-query'

import { usersApi } from '@/features/user/api/usersApi'
import { QueryKeys } from '@/lib/query-keys'

type UseUserRegionsQueryOptions = {
  /** Gates the request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
}

// The full region catalog with the current user's stored preference per
// region (GET /users/me/regions).
export const useUserRegionsQuery = ({
  enabled = true,
}: UseUserRegionsQueryOptions = {}) =>
  useQuery({
    queryKey: [QueryKeys.UserRegions],
    queryFn: async () => {
      const response = await usersApi.listMyRegions()
      return response.data
    },
    enabled,
  })
