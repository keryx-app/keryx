import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '@/api/users'

import { useNewsletterPreferenceQuery } from './useNewsletterPreferenceQuery'

vi.mock('@/api/users', () => ({
  usersApi: { getMyNewsletter: vi.fn() },
}))

const getMyNewsletterMock = vi.mocked(usersApi.getMyNewsletter)

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider
    client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
  >
    {children}
  </QueryClientProvider>
)

describe('useNewsletterPreferenceQuery', () => {
  beforeEach(() => getMyNewsletterMock.mockReset())

  it('returns the stored preference', async () => {
    const preference = {
      frequency: 'weekly',
      send_hour: 7,
      weekday: 'monday',
      timezone: 'Europe/Athens',
      next_send_at: '2026-11-16T05:00:00Z',
    }
    // @ts-expect-error only the fields the hook reads matter here
    getMyNewsletterMock.mockResolvedValue({ data: preference })

    const { result } = renderHook(() => useNewsletterPreferenceQuery(), {
      wrapper,
    })

    await waitFor(() => expect(result.current.data).toEqual(preference))
  })

  it('returns null when the newsletter is off', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    getMyNewsletterMock.mockResolvedValue({ data: null })

    const { result } = renderHook(() => useNewsletterPreferenceQuery(), {
      wrapper,
    })

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toBeNull()
  })

  it('does not fetch while disabled', () => {
    renderHook(() => useNewsletterPreferenceQuery({ enabled: false }), {
      wrapper,
    })

    expect(getMyNewsletterMock).not.toHaveBeenCalled()
  })
})
