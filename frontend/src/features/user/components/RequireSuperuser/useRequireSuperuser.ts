import { useState } from 'react'
import { useLocation } from '@tanstack/react-router'

import { useCurrentUser } from '../../hooks/useCurrentUser'

export const useRequireSuperuser = () => {
  const { user, isLoading, isAuthenticated } = useCurrentUser()
  const location = useLocation()
  // Captured once on mount so the redirect target reflects the protected
  // route we started on, not a subsequent render where `location` may
  // already point at the in-flight redirect itself (which would otherwise
  // nest the `next` param deeper on every re-render). Same rationale as
  // useRequireAuth.
  const [next] = useState(() => location.href)

  return {
    isLoading,
    isAuthenticated,
    isSuperuser: user?.is_superuser ?? false,
    next,
  }
}
