import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'

import { refreshCurrentUser, useCurrentUser } from '@/hooks/useCurrentUser'
import { setAuthHint } from '@/utils/authHint'

import { authApi } from '../../api/authApi'

export const useUserMenu = () => {
  const { isAuthenticated } = useCurrentUser()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const logout = async () => {
    await authApi.logout()
    setAuthHint(false)
    // Drop every cached query so the next user on this tab never sees the
    // previous user's feed, Top stories or preferences. The current user is not
    // cached in React Query, so refreshCurrentUser still refetches it.
    queryClient.clear()
    refreshCurrentUser()
    await navigate({ to: '/' })
  }

  return { isAuthenticated, logout }
}
