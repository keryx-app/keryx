import { useEffect, useState } from 'react'

import type { UserRead } from '#/api/openapi'

import { usersApi } from '../api/usersApi'

export const useCurrentUser = () => {
  const [user, setUser] = useState<UserRead | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let isMounted = true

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
  }, [])

  return { user, isLoading, isAuthenticated: user !== null }
}
