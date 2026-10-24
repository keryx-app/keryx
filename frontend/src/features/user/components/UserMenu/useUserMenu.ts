import { useNavigate } from '@tanstack/react-router'

import { refreshCurrentUser, useCurrentUser } from '@/hooks/useCurrentUser'
import { setAuthHint } from '@/utils/authHint'

import { authApi } from '../../api/authApi'

export const useUserMenu = () => {
  const { user, isAuthenticated } = useCurrentUser()
  const navigate = useNavigate()

  const logout = async () => {
    await authApi.logout()
    setAuthHint(false)
    refreshCurrentUser()
    await navigate({ to: '/' })
  }

  return { user, isAuthenticated, logout }
}
