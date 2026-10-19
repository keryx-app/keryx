import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { QueryKeys } from '@/lib/query-keys'

import { usersApi } from '../usersApi'
import { useCompleteOnboardingMutation } from './useCompleteOnboardingMutation'

const refreshCurrentUserMock = vi.fn()

vi.mock('../../hooks/useCurrentUser', () => ({
  refreshCurrentUser: () => refreshCurrentUserMock(),
}))
vi.mock('../usersApi', () => ({
  usersApi: { completeOnboarding: vi.fn() },
}))

const completeOnboardingMock = vi.mocked(usersApi.completeOnboarding)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { wrapper, queryClient }
}

describe('useCompleteOnboardingMutation', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // @ts-expect-error only the fields the hook reads matter here
    completeOnboardingMock.mockResolvedValue({ data: undefined })
  })

  it('completes onboarding, refreshes the user and the feed, then calls onSuccess', async () => {
    const onSuccess = vi.fn()
    const { wrapper, queryClient } = createWrapper()
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')
    const { result } = renderHook(
      () => useCompleteOnboardingMutation({ onSuccess }),
      {
        wrapper,
      },
    )

    act(() => result.current.mutate())

    await waitFor(() => expect(onSuccess).toHaveBeenCalled())
    expect(completeOnboardingMock).toHaveBeenCalledTimes(1)
    expect(refreshCurrentUserMock).toHaveBeenCalled()
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: [QueryKeys.News] })
  })

  it('does not refresh or call onSuccess when the request fails', async () => {
    completeOnboardingMock.mockRejectedValue(new Error('boom'))
    const onSuccess = vi.fn()
    const { wrapper } = createWrapper()
    const { result } = renderHook(
      () => useCompleteOnboardingMutation({ onSuccess }),
      {
        wrapper,
      },
    )

    act(() => result.current.mutate())

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(refreshCurrentUserMock).not.toHaveBeenCalled()
    expect(onSuccess).not.toHaveBeenCalled()
  })
})
