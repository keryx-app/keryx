import { useEffect, useState } from 'react'
import { getRouteApi, useNavigate } from '@tanstack/react-router'
import axios from 'axios'

import { authApi } from '../../api/authApi'
import { refreshCurrentUser } from '../../hooks/useCurrentUser'

const routeApi = getRouteApi('/auth/verify')

export const useVerify = () => {
  const [error, setError] = useState<string | null>(null)
  const [isSuccess, setIsSuccess] = useState(false)
  const navigate = useNavigate()
  const { token } = routeApi.useSearch()

  useEffect(() => {
    let isMounted = true

    const verify = async () => {
      try {
        await authApi.verifyUser({ token })
        if (!isMounted) return
        setIsSuccess(true)
        refreshCurrentUser()
        await navigate({ to: '/' })
      } catch (err) {
        if (!isMounted) return
        const detail = axios.isAxiosError(err)
          ? err.response?.data?.detail
          : undefined
        setError(
          typeof detail === 'string'
            ? detail
            : 'Something went wrong. Please try again.',
        )
      }
    }

    void verify()

    return () => {
      isMounted = false
    }
  }, [token, navigate])

  return { error, isSuccess }
}
