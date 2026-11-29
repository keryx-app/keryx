import { useEffect, useRef, useState } from 'react'
import axios from 'axios'

import { useUnsubscribeNewsletterMutation } from '../../api/mutations/useUnsubscribeNewsletterMutation'

export type UnsubscribeStatus = 'pending' | 'success' | 'invalid' | 'error'

// Unsubscribes once on mount. The ref stops StrictMode's double effect
// from sending a second request, and the status lives in local state
// because StrictMode's remount detaches the mutation observer.
export const useUnsubscribeResult = (token: string): UnsubscribeStatus => {
  const { mutateAsync } = useUnsubscribeNewsletterMutation()
  const [status, setStatus] = useState<UnsubscribeStatus>(
    token ? 'pending' : 'invalid',
  )
  const sent = useRef(false)

  useEffect(() => {
    if (!token || sent.current) return
    sent.current = true
    mutateAsync(token).then(
      () => setStatus('success'),
      (err: unknown) =>
        setStatus(
          axios.isAxiosError(err) && err.response?.status === 400
            ? 'invalid'
            : 'error',
        ),
    )
  }, [token, mutateAsync])

  return status
}
