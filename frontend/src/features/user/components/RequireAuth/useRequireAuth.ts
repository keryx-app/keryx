import { useLocation } from '@tanstack/react-router'

import { useCurrentUser } from '../../hooks/useCurrentUser'

export const useRequireAuth = () => {
  const { isLoading, isAuthenticated } = useCurrentUser()
  const location = useLocation()

  return { isLoading, isAuthenticated, next: location.href }
}
