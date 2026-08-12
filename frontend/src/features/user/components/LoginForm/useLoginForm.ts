import { useState } from 'react'
import { useForm } from '@tanstack/react-form'
import { getRouteApi, useNavigate } from '@tanstack/react-router'
import axios from 'axios'

import { authApi } from '../../api/authApi'
import { setAuthHint } from '../../hooks/authHint'
import { refreshCurrentUser } from '../../hooks/useCurrentUser'

const routeApi = getRouteApi('/auth/login')

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export const validateEmail = ({ value }: { value: string }) => {
  if (!value) return 'Email is required'
  if (!EMAIL_PATTERN.test(value)) return 'Enter a valid email address'
  return undefined
}

export const validatePassword = ({ value }: { value: string }) => {
  if (!value) return 'Password is required'
  return undefined
}

export const useLoginForm = () => {
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()
  const { next } = routeApi.useSearch()

  const form = useForm({
    defaultValues: {
      email: '',
      password: '',
    },
    onSubmit: async ({ value }) => {
      setError(null)

      try {
        await authApi.login(value.email, value.password)
        setAuthHint(true)
        refreshCurrentUser()
        await navigate({ to: next ?? '/' })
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
