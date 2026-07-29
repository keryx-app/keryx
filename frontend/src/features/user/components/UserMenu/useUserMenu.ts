import { useNavigate } from '@tanstack/react-router'

import { authApi } from '../../api/authApi'
import { refreshCurrentUser, useCurrentUser } from '../../hooks/useCurrentUser'

export const useUserMenu = () => {
  const { user, isLoading, isAuthenticated } = useCurrentUser()
  const navigate = useNavigate()

  const logout = async () => {
    await authApi.authCookieLogoutAuthLogoutPost()
    refreshCurrentUser()
    await navigate({ to: '/' })
  }

  return { user, isLoading, isAuthenticated, logout }
}
