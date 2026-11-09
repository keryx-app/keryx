import { useMutation, useQueryClient } from '@tanstack/react-query'

import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

// Turns the newsletter off (DELETE /users/me/newsletter).
export const useDisableNewsletterMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      await usersApi.deleteMyNewsletter()
    },
    onSuccess: () => {
      queryClient.setQueryData([QueryKeys.Newsletter], null)
    },
  })
}
