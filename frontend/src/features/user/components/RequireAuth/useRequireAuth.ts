import { useState } from 'react'
import { useLocation } from '@tanstack/react-router'

import { useCurrentUser } from '../../hooks/useCurrentUser'

export const useRequireAuth = () => {
  const { user, isLoading, isAuthenticated } = useCurrentUser()
  const location = useLocation()
  // Captured once on mount so the redirect target reflects the protected
  // route we started on, not a subsequent render where `location` may
  // already point at the in-flight redirect itself (which would otherwise
  // nest the `next` param deeper on every re-render).
  const [next] = useState(() => location.href)

  const needsOnboarding =
    isAuthenticated && user != null && !user.has_completed_onboarding

  return { isLoading, isAuthenticated, needsOnboarding, next }
}
