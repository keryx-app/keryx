import { useState } from 'react'
import axios from 'axios'

import { authApi } from '../../api/authApi'
import { useCurrentUser } from '../../hooks/useCurrentUser'

export const useResendVerificationEmail = () => {
  const { user } = useCurrentUser()
  const [error, setError] = useState<string | null>(null)
  const [isSuccess, setIsSuccess] = useState(false)
  const [isSending, setIsSending] = useState(false)

  const resend = async () => {
    if (!user) return
    setError(null)
    setIsSuccess(false)
    setIsSending(true)
    try {
      await authApi.requestVerifyToken({ email: user.email })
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
    } finally {
      setIsSending(false)
    }
  }

  return { email: user?.email ?? '', resend, isSending, error, isSuccess }
}
