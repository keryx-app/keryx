import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { FeedSettingsIn } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

// Saves the reader's feed settings (PUT /users/me/feed-settings), caches
// what was stored, and refetches what they shape: All news (paywall filter
// and breaking boost), Top stories and story pages (breaking boost and
// flags).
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
      void queryClient.invalidateQueries({ queryKey: [QueryKeys.TopStories] })
      void queryClient.invalidateQueries({ queryKey: [QueryKeys.Story] })
    },
  })
}
