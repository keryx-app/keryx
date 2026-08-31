import type { ReactNode } from 'react'
import { Navigate } from '@tanstack/react-router'

import { useCurrentUser } from '../../hooks/useCurrentUser'

export type RedirectAuthenticatedProps = {
  /** Where to send a signed-in visitor. */
  to: string
  children: ReactNode
}

/**
 * Wraps a public page (e.g. the marketing homepage) that a signed-in user has
 * no reason to see. `isAuthenticated` is seeded from the persisted auth hint,
 * so a returning user is redirected on first paint with no flash of the page.
 * The redirect replaces history so the back button doesn't bounce between the
 * page and its target.
 */
export const RedirectAuthenticated = ({
  to,
  children,
}: RedirectAuthenticatedProps) => {
  const { isAuthenticated } = useCurrentUser()

  if (isAuthenticated) {
    return <Navigate to={to} replace />
  }

  return children
}
