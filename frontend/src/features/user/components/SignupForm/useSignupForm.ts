import { useState } from 'react'
import { useForm } from '@tanstack/react-form'
import axios from 'axios'

import { authApi } from '../../api/authApi'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export const validateEmail = ({ value }: { value: string }) => {
  if (!value) return 'Email is required'
  if (!EMAIL_PATTERN.test(value)) return 'Enter a valid email address'
  return undefined
}

export const validatePassword = ({ value }: { value: string }) => {
  if (!value) return 'Password is required'
  if (value.length < 8) return 'Password must be at least 8 characters'
  return undefined
}

export const useSignupForm = () => {
  const [error, setError] = useState<string | null>(null)
  const [isSuccess, setIsSuccess] = useState(false)

  const form = useForm({
    defaultValues: {
      email: '',
      password: '',
    },
    onSubmit: async ({ value }) => {
      setError(null)

      try {
        await authApi.registerRegisterAuthRegisterPost(value)
        setIsSuccess(true)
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

  return { form, error, isSuccess }
}
