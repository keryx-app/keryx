import { useNavigate } from '@tanstack/react-router'

import { authApi } from '@/features/user/api/authApi'
import {
  refreshCurrentUser,
  useCurrentUser,
} from '@/features/user/hooks/useCurrentUser'

export const useNavigationMenu = () => {
  const { user, isLoading, isAuthenticated } = useCurrentUser()
  const navigate = useNavigate()

  const logout = async () => {
    await authApi.authCookieLogoutAuthLogoutPost()
    refreshCurrentUser()
    await navigate({ to: '/' })
  }

  return { user, isLoading, isAuthenticated, logout }
}
