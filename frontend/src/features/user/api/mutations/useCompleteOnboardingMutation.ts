import { useMutation, useQueryClient } from '@tanstack/react-query'

import { usersApi } from '@/api/users'
import { refreshCurrentUser } from '@/hooks/useCurrentUser'
import { QueryKeys } from '@/lib/query-keys'

type UseCompleteOnboardingOptions = {
  /** Called once the user and feed refreshes have been triggered. */
  onSuccess?: () => void
}

// Records that the user finished (or skipped) onboarding. Refreshing the
// cached user stops RequireAuth redirecting to /onboarding/topics, and the
// feed is refetched because the backend rebuilds it on completion.
export const useCompleteOnboardingMutation = ({
  onSuccess,
}: UseCompleteOnboardingOptions = {}) => {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: async () => {
      await usersApi.completeOnboarding()
    },
    onSuccess: async () => {
      refreshCurrentUser()
      await queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
      onSuccess?.()
    },
  })
}
