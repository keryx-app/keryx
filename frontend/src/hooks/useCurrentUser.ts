import { useEffect, useState, useSyncExternalStore } from 'react'

import type { UserRead } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { getAuthHint, setAuthHint } from '@/utils/authHint'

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
  // Seeded from the last confirmed auth state so consumers like the navbar
  // can render the right buttons before this request resolves.
  const [isAuthenticated, setIsAuthenticated] = useState(getAuthHint)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let isMounted = true
    setIsLoading(true)
    // Re-read the hint on every effect run (not just initial mount) so an
    // already-mounted instance (e.g. the root layout's UserMenu) picks up a
    // hint just written by setAuthHint() in the same tick refreshCurrentUser()
    // was called, instead of waiting for this request to resolve.
    setIsAuthenticated(getAuthHint())

    usersApi
      .getCurrentUser()
      .then((response) => {
        if (!isMounted) return
        const userData = response.data as UserRead | null
        setUser(userData)
        if (userData != null) {
          setIsAuthenticated(true)
          setAuthHint(true)
        } else {
          setIsAuthenticated(false)
          setAuthHint(false)
        }
      })
      .catch(() => {
        if (!isMounted) return
        setUser(null)
        setIsAuthenticated(false)
        setAuthHint(false)
      })
      .finally(() => {
        if (isMounted) setIsLoading(false)
      })

    return () => {
      isMounted = false
    }
  }, [currentVersion])

  return { user, isLoading, isAuthenticated }
}
