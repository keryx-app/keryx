import { useEffect, useState, useSyncExternalStore } from 'react'

import type { UserRead } from '@/api/openapi'

import { usersApi } from '../api/usersApi'

let version = 0
const listeners = new Set<() => void>()

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

const getVersion = () => version

/**
 * Tells every mounted useCurrentUser instance to refetch. Needed because
 * NavigationMenu lives in the root layout and never remounts on navigation,
 * so it otherwise keeps showing the auth state from its initial fetch.
 */
export const refreshCurrentUser = () => {
  version += 1
  listeners.forEach((listener) => listener())
}

export const useCurrentUser = () => {
  const currentVersion = useSyncExternalStore(subscribe, getVersion, getVersion)
  const [user, setUser] = useState<UserRead | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let isMounted = true
    setIsLoading(true)

    usersApi
      .usersCurrentUserAuthUsersMeGet()
      .then((response) => {
        if (isMounted) setUser(response.data)
      })
      .catch(() => {
        if (isMounted) setUser(null)
      })
      .finally(() => {
        if (isMounted) setIsLoading(false)
      })

    return () => {
      isMounted = false
    }
  }, [currentVersion])

  return { user, isLoading, isAuthenticated: user !== null }
}
