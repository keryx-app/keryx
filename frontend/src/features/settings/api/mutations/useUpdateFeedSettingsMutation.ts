import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { FeedSettingsIn } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

// Saves the reader's feed settings (PUT /users/me/feed-settings), caches
// what was stored, and refetches All news, which the backend filters with
// them.
export const useUpdateFeedSettingsMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: FeedSettingsIn) => {
      const response = await usersApi.updateMyFeedSettings(payload)
      return response.data
    },
    onSuccess: (settings) => {
      queryClient.setQueryData([QueryKeys.FeedSettings], settings)
      void queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
    },
  })
}
