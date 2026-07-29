import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'

import { authApi } from '@/features/user/api/authApi'
import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

export const useNavigationMenu = () => {
  const { user, isLoading, isAuthenticated } = useCurrentUser()
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const navigate = useNavigate()

  const logout = async () => {
    await authApi.authCookieLogoutAuthLogoutPost()
    setIsLoggingOut(true)
    await navigate({ to: '/' })
  }

  return {
    user,
    isLoading,
    isAuthenticated: isAuthenticated && !isLoggingOut,
    logout,
  }
}
