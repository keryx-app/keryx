import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { RegionPreferenceIn } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

type UseUpdateUserRegionsMutationOptions = {
  /** Called with the preferences that were saved, after cache invalidation has been queued. */
  onSuccess?: (preferences: RegionPreferenceIn[]) => void
}

// Replaces every stored region preference for the current user
// (PUT /users/me/regions), then refetches the feed and the user's regions.
export const useUpdateUserRegionsMutation = ({
  onSuccess,
}: UseUpdateUserRegionsMutationOptions = {}) => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: async (preferences: RegionPreferenceIn[]) => {
      await usersApi.updateMyRegions({ preferences })
    },
    onSuccess: (_, preferences) => {
      queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
      queryClient.invalidateQueries({ queryKey: [QueryKeys.UserRegions] })
      queryClient.invalidateQueries({ queryKey: [QueryKeys.TopStories] })
      onSuccess?.(preferences)
    },
  })
}
