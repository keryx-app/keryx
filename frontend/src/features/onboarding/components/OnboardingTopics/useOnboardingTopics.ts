import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'

import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'
import { usersApi } from '@/features/user/api/usersApi'
import { refreshCurrentUser } from '@/features/user/hooks/useCurrentUser'
import { QueryKeys } from '@/lib/query-keys'

export const useOnboardingTopics = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // "Save" and "Skip" end the same way: record completion, refresh the cached
  // user so the RequireAuth gate stops redirecting, then go to /news.
  const finish = async () => {
    await usersApi.completeOnboarding()
    refreshCurrentUser()
    await queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
    await navigate({ to: '/news' })
  }

  const { tags, isLoading, setPreference, save, isSaving } =
    useTopicPreferences({
      enabled: true,
      onSaved: finish,
    })

  const { mutate: skip, isPending: isSkipping } = useMutation({
    mutationFn: finish,
  })

  return { tags, isLoading, setPreference, save, isSaving, skip, isSkipping }
}
