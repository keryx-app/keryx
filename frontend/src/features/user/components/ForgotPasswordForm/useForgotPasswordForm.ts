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

export const useForgotPasswordForm = () => {
  const [error, setError] = useState<string | null>(null)
  const [isSuccess, setIsSuccess] = useState(false)

  const form = useForm({
    defaultValues: {
      email: '',
    },
    onSubmit: async ({ value }) => {
      setError(null)

      try {
        await authApi.forgotPassword({ email: value.email })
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
