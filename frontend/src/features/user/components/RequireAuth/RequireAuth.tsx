import type { ReactNode } from 'react'
import { Navigate } from '@tanstack/react-router'

import { useRequireAuth } from './useRequireAuth'

export type RequireAuthProps = {
  children: ReactNode
}

export const RequireAuth = ({ children }: RequireAuthProps) => {
  const { isLoading, isAuthenticated, next } = useRequireAuth()

  if (isLoading) return null

  if (!isAuthenticated) {
    return <Navigate to="/auth/login" search={{ next }} replace />
  }

  return children
}
