import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { AxiosResponse } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '@/api/users'

import { useMarkSeen } from './useMarkSeen'

vi.mock('@/api/users', () => ({
  usersApi: { markNewsSeen: vi.fn() },
}))

const markNewsSeenMock = vi.mocked(usersApi.markNewsSeen)

const makeWrapper = (queryClient: QueryClient) => {
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return Wrapper
}

const newClient = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false } } })

describe('useMarkSeen', () => {
  beforeEach(() => {
    markNewsSeenMock.mockReset()
  })

  it('returns the previous visit', async () => {
    markNewsSeenMock.mockResolvedValue({
      data: { previous_seen_at: '2026-11-20T09:00:00Z' },
    } as AxiosResponse)

    const { result } = renderHook(() => useMarkSeen(), {
      wrapper: makeWrapper(newClient()),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.previousSeenAt).toBe('2026-11-20T09:00:00Z')
  })

  it('returns null for a first-time reader', async () => {
    markNewsSeenMock.mockResolvedValue({
      data: { previous_seen_at: null },
    } as AxiosResponse)

    const { result } = renderHook(() => useMarkSeen(), {
      wrapper: makeWrapper(newClient()),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.previousSeenAt).toBeNull()
  })

  it('stamps once per page load, however often it mounts', async () => {
    markNewsSeenMock.mockResolvedValue({
      data: { previous_seen_at: '2026-11-20T09:00:00Z' },
    } as AxiosResponse)
    const wrapper = makeWrapper(newClient())

    const first = renderHook(() => useMarkSeen(), { wrapper })
    await waitFor(() => expect(first.result.current.isLoading).toBe(false))
    first.unmount()
    const second = renderHook(() => useMarkSeen(), { wrapper })
    renderHook(() => useMarkSeen(), { wrapper })

    expect(second.result.current.previousSeenAt).toBe('2026-11-20T09:00:00Z')
    expect(markNewsSeenMock).toHaveBeenCalledTimes(1)
  })

  it('stamps again on a new page load', async () => {
    markNewsSeenMock
      .mockResolvedValueOnce({
        data: { previous_seen_at: null },
      } as AxiosResponse)
      .mockResolvedValueOnce({
        data: { previous_seen_at: '2026-11-26T09:00:00Z' },
      } as AxiosResponse)

    const first = renderHook(() => useMarkSeen(), {
      wrapper: makeWrapper(newClient()),
    })
    await waitFor(() => expect(first.result.current.isLoading).toBe(false))
    // A reload starts with an empty query cache.
    const reloaded = renderHook(() => useMarkSeen(), {
      wrapper: makeWrapper(newClient()),
    })

    await waitFor(() => expect(reloaded.result.current.isLoading).toBe(false))
    expect(first.result.current.previousSeenAt).toBeNull()
    expect(reloaded.result.current.previousSeenAt).toBe('2026-11-26T09:00:00Z')
    expect(markNewsSeenMock).toHaveBeenCalledTimes(2)
  })
})
