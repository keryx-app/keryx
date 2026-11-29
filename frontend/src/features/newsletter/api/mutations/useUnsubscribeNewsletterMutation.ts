import { useMutation, useQueryClient } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { newsletterApi } from '../newsletterApi'

// Turns the newsletter off for whoever the signed token belongs to
// (POST /newsletter/unsubscribe). Works without logging in.
export const useUnsubscribeNewsletterMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (token: string) => {
      await newsletterApi.unsubscribeNewsletter(token)
    },
    onSuccess: () => {
      // The token may not belong to the signed-in reader, so refetch
      // rather than assume the cached preference is now off.
      void queryClient.invalidateQueries({ queryKey: [QueryKeys.Newsletter] })
    },
  })
}
