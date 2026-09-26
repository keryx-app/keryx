import { useState } from 'react'
import { useForm } from '@tanstack/react-form'
import { getRouteApi, useNavigate } from '@tanstack/react-router'
import axios from 'axios'

import { authApi } from '../../api/authApi'

const routeApi = getRouteApi('/auth/reset-password')

export const validatePassword = ({ value }: { value: string }) => {
  if (!value) return 'Password is required'
  if (value.length < 8) return 'Password must be at least 8 characters'
  return undefined
}

export const useResetPasswordForm = () => {
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()
  const { token } = routeApi.useSearch()

  const form = useForm({
    defaultValues: {
      password: '',
    },
    onSubmit: async ({ value }) => {
      setError(null)

      try {
        await authApi.resetPassword({ token, password: value.password })
        await navigate({ to: '/auth/login' })
      } catch (err) {
        const detail = axios.isAxiosError(err)
          ? err.response?.data?.detail
          : undefined
        setError(
          typeof detail === 'string'
            ? detail
            : 'Something went wrong. Please try again.',
        )
      }
    },
  })

  return { form, error }
}
