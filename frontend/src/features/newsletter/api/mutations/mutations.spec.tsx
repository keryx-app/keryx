import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

import { useDisableNewsletterMutation } from './useDisableNewsletterMutation'
import { useUpdateNewsletterPreferenceMutation } from './useUpdateNewsletterPreferenceMutation'

vi.mock('@/api/users', () => ({
  usersApi: { updateMyNewsletter: vi.fn(), deleteMyNewsletter: vi.fn() },
}))

const updateMock = vi.mocked(usersApi.updateMyNewsletter)
const deleteMock = vi.mocked(usersApi.deleteMyNewsletter)

const setup = () => {
  const queryClient = new QueryClient()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { queryClient, wrapper }
}

const stored = {
  frequency: 'daily' as const,
  send_hour: 8,
  weekday: null,
  timezone: 'Asia/Tokyo',
  next_send_at: '2026-11-09T23:00:00Z',
}

describe('newsletter mutations', () => {
  beforeEach(() => {
    updateMock.mockReset()
    deleteMock.mockReset()
  })

  it('PUTs the preference and caches what the server stored', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    updateMock.mockResolvedValue({ data: stored })
    const { queryClient, wrapper } = setup()
    const { result } = renderHook(
      () => useUpdateNewsletterPreferenceMutation(),
      { wrapper },
    )

    act(() =>
      result.current.mutate({
        frequency: 'daily',
        send_hour: 8,
        weekday: null,
        timezone: 'Asia/Tokyo',
      }),
    )

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(updateMock).toHaveBeenCalledWith({
      frequency: 'daily',
      send_hour: 8,
      weekday: null,
      timezone: 'Asia/Tokyo',
    })
    expect(queryClient.getQueryData([QueryKeys.Newsletter])).toEqual(stored)
  })

  it('DELETEs the preference and caches null', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    deleteMock.mockResolvedValue({ data: undefined })
    const { queryClient, wrapper } = setup()
    queryClient.setQueryData([QueryKeys.Newsletter], stored)
    const { result } = renderHook(() => useDisableNewsletterMutation(), {
      wrapper,
    })

    act(() => result.current.mutate())

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(deleteMock).toHaveBeenCalled()
    expect(queryClient.getQueryData([QueryKeys.Newsletter])).toBeNull()
  })
})
