import { useQuery } from '@tanstack/react-query'

import type { NewsletterPreferenceOut } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

type UseNewsletterPreferenceQueryOptions = {
  /** Gates the request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
}

// The current user's newsletter schedule (GET /users/me/newsletter);
// null means the newsletter is off.
export const useNewsletterPreferenceQuery = ({
  enabled = true,
}: UseNewsletterPreferenceQueryOptions = {}) =>
  useQuery({
    queryKey: [QueryKeys.Newsletter],
    queryFn: async (): Promise<NewsletterPreferenceOut | null> => {
      const response = await usersApi.getMyNewsletter()
      // The generated type omits null, but the endpoint returns it when off.
      return response.data
    },
    enabled,
  })
