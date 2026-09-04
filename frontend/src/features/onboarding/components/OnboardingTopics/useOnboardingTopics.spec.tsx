import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { TagPreference } from '@/api/openapi'
import { usersApi } from '@/features/user/api/usersApi'

import { useOnboardingTopics } from './useOnboardingTopics'

const navigateMock = vi.fn()
const refreshCurrentUserMock = vi.fn()

vi.mock('@tanstack/react-router', () => ({
  useNavigate: () => navigateMock,
}))
vi.mock('@/features/user/hooks/useCurrentUser', () => ({
  refreshCurrentUser: () => refreshCurrentUserMock(),
}))
vi.mock('@/features/user/api/usersApi', () => ({
  usersApi: {
    listMyTags: vi.fn(),
    updateMyTags: vi.fn(),
    completeOnboarding: vi.fn(),
  },
}))

const listMyTagsMock = vi.mocked(usersApi.listMyTags)
const updateMyTagsMock = vi.mocked(usersApi.updateMyTags)
const completeOnboardingMock = vi.mocked(usersApi.completeOnboarding)

const tag = (id: string, preference: TagPreference = 'normal') => ({
  id,
  title: id,
  category: { id: 'c1', name: 'Sports' },
  preference,
})

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

describe('useOnboardingTopics', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // @ts-expect-error only the fields the hook reads matter here
    listMyTagsMock.mockResolvedValue({ data: { tags: [tag('football')] } })
    // @ts-expect-error ditto
    updateMyTagsMock.mockResolvedValue({ data: { tags: [] } })
    // @ts-expect-error ditto
    completeOnboardingMock.mockResolvedValue({ data: undefined })
  })

  it('skip calls completeOnboarding then navigates to /news', async () => {
    const { result } = renderHook(() => useOnboardingTopics(), {
      wrapper: createWrapper(),
    })

    act(() => result.current.skip())

    await waitFor(() => expect(completeOnboardingMock).toHaveBeenCalled())
    await waitFor(() =>
      expect(navigateMock).toHaveBeenCalledWith({ to: '/news' }),
    )
    expect(updateMyTagsMock).not.toHaveBeenCalled()
  })

  it('save persists preferences, then completes onboarding, then navigates', async () => {
    const { result } = renderHook(() => useOnboardingTopics(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.tags).toHaveLength(1))
    act(() => result.current.setPreference('football', 'muted'))

    act(() => result.current.save())

    await waitFor(() =>
      expect(updateMyTagsMock).toHaveBeenCalledWith({
        preferences: [{ tag_id: 'football', preference: 'muted' }],
      }),
    )
    await waitFor(() => expect(completeOnboardingMock).toHaveBeenCalled())
    await waitFor(() =>
      expect(navigateMock).toHaveBeenCalledWith({ to: '/news' }),
    )
  })
})
