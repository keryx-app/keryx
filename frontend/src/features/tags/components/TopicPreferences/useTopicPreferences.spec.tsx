import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { TagPreference } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

import { useTopicPreferences } from './useTopicPreferences'

vi.mock('@/api/users', () => ({
  usersApi: { listMyTags: vi.fn(), updateMyTags: vi.fn() },
}))

const listMyTagsMock = vi.mocked(usersApi.listMyTags)
const updateMyTagsMock = vi.mocked(usersApi.updateMyTags)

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
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { wrapper, queryClient }
}

describe('useTopicPreferences', () => {
  beforeEach(() => {
    listMyTagsMock.mockReset()
    updateMyTagsMock.mockReset()
    // @ts-expect-error only the fields the hook reads matter here
    listMyTagsMock.mockResolvedValue({
      data: { tags: [tag('football', 'muted')] },
    })
    // @ts-expect-error only the fields the hook reads matter here
    updateMyTagsMock.mockResolvedValue({ data: { tags: [] } })
  })

  it('does not fetch while disabled', () => {
    const { wrapper } = createWrapper()
    renderHook(() => useTopicPreferences({ enabled: false }), { wrapper })
    expect(listMyTagsMock).not.toHaveBeenCalled()
  })

  it('exposes each tag with its server preference', async () => {
    const { wrapper } = createWrapper()
    const { result } = renderHook(() => useTopicPreferences(), { wrapper })

    await waitFor(() =>
      expect(result.current.tags).toEqual([
        expect.objectContaining({ id: 'football', preference: 'muted' }),
      ]),
    )
  })

  it('setPreference updates the pending value without calling the API', async () => {
    const { wrapper } = createWrapper()
    const { result } = renderHook(() => useTopicPreferences(), { wrapper })
    await waitFor(() => expect(result.current.tags).toHaveLength(1))

    act(() => result.current.setPreference('football', 'priority'))

    expect(result.current.tags[0].preference).toBe('priority')
    expect(updateMyTagsMock).not.toHaveBeenCalled()
  })

  it('save sends the full list, invalidates news + user tags, then calls onSaved', async () => {
    const onSaved = vi.fn()
    const { wrapper, queryClient } = createWrapper()
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')
    const { result } = renderHook(() => useTopicPreferences({ onSaved }), {
      wrapper,
    })
    await waitFor(() => expect(result.current.tags).toHaveLength(1))
    act(() => result.current.setPreference('football', 'priority'))

    act(() => result.current.save())

    await waitFor(() =>
      expect(updateMyTagsMock).toHaveBeenCalledWith({
        preferences: [{ tag_id: 'football', preference: 'priority' }],
      }),
    )
    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: [QueryKeys.News] })
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: [QueryKeys.UserTags],
      })
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: [QueryKeys.TopStories],
      })
      expect(onSaved).toHaveBeenCalled()
    })
  })
})
