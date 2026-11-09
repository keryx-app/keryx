import { useMutation, useQueryClient } from '@tanstack/react-query'

import type { NewsletterPreferenceIn } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

// Turns the newsletter on or changes its schedule (PUT /users/me/newsletter),
// then caches the stored preference, including its new next_send_at.
export const useUpdateNewsletterPreferenceMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: NewsletterPreferenceIn) => {
      const response = await usersApi.updateMyNewsletter(payload)
      return response.data
    },
    onSuccess: (preference) => {
      queryClient.setQueryData([QueryKeys.Newsletter], preference)
    },
  })
}
