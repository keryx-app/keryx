import type { ReactNode } from 'react'
import { Navigate } from '@tanstack/react-router'

import { useRequireAuth } from './useRequireAuth'

export type RequireAuthProps = {
  children: ReactNode
  /**
   * Set on the verify-email route itself so an unverified user isn't
   * redirected to it in an infinite loop.
   */
  skipVerificationGate?: boolean
  /**
   * Set on the onboarding route itself so a not-yet-onboarded user isn't
   * redirected to it in an infinite loop.
   */
  skipOnboardingGate?: boolean
}

export const RequireAuth = ({
  children,
  skipVerificationGate = false,
  skipOnboardingGate = false,
}: RequireAuthProps) => {
  const {
    isLoading,
    isAuthenticated,
    needsVerification,
    needsOnboarding,
    next,
  } = useRequireAuth()

  if (isLoading) return null

  if (!isAuthenticated) {
    return <Navigate to="/auth/login" search={{ next }} replace />
  }

  if (needsVerification && !skipVerificationGate) {
    return <Navigate to="/auth/verify-email" replace />
  }

  if (needsOnboarding && !skipOnboardingGate) {
    return <Navigate to="/onboarding/topics" replace />
  }

  return children
}
