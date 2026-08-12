import { useNavigate } from '@tanstack/react-router'

import { authApi } from '../../api/authApi'
import { setAuthHint } from '../../hooks/authHint'
import { refreshCurrentUser, useCurrentUser } from '../../hooks/useCurrentUser'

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
