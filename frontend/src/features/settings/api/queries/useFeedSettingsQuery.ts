import { useQuery } from '@tanstack/react-query'

import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

// The reader's Settings -> Feed choices (GET /users/me/feed-settings).
export const useFeedSettingsQuery = () =>
  useQuery({
    queryKey: [QueryKeys.FeedSettings],
    queryFn: async () => {
      const response = await usersApi.getMyFeedSettings()
      return response.data
    },
  })
