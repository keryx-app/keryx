import type { ReactNode } from 'react'
import { Navigate } from '@tanstack/react-router'

import { useRequireSuperuser } from './useRequireSuperuser'

export type RequireSuperuserProps = {
  children: ReactNode
}

export const RequireSuperuser = ({ children }: RequireSuperuserProps) => {
  const { isLoading, isAuthenticated, isSuperuser, next } =
    useRequireSuperuser()

  if (isLoading) return null

  if (!isAuthenticated) {
    return <Navigate to="/auth/login" search={{ next }} replace />
  }

  if (!isSuperuser) {
    return <Navigate to="/news" replace />
  }

  return children
}
