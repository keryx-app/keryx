import type { ReactNode } from 'react'
import { Navigate } from '@tanstack/react-router'

import { useRequireAuth } from './useRequireAuth'

export type RequireAuthProps = {
  children: ReactNode
  /**
   * Set on the onboarding route itself so a not-yet-onboarded user isn't
   * redirected to it in an infinite loop.
   */
  skipOnboardingGate?: boolean
}

export const RequireAuth = ({
  children,
  skipOnboardingGate = false,
}: RequireAuthProps) => {
  const { isLoading, isAuthenticated, needsOnboarding, next } = useRequireAuth()

  if (isLoading) return null

  if (!isAuthenticated) {
    return <Navigate to="/auth/login" search={{ next }} replace />
  }

  if (needsOnboarding && !skipOnboardingGate) {
    return <Navigate to="/onboarding/topics" replace />
  }

  return children
}
