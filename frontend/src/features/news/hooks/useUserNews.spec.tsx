import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '../api/newsApi'
import { useUserNews } from './useUserNews'

vi.mock('../api/newsApi', () => ({
  newsApi: { listNews: vi.fn() },
}))

const getNewsMock = vi.mocked(newsApi.listNews)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

describe('useUserNews', () => {
  beforeEach(() => {
    getNewsMock.mockReset()
  })

  it('starts in a loading state', () => {
    getNewsMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.news).toEqual([])
  })

  it('exposes the news items once the request resolves', async () => {
    const items = [
      {
        id: '1',
        title: 'Breaking news',
        url: 'https://example.com/1',
        date: '2026-07-30T00:00:00Z',
        external_id: null,
        news_source: { id: 's1', name: 'Example Source' },
        tag: null,
      },
    ]
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValueOnce({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual(items)
    expect(result.current.isError).toBe(false)
  })

  it('reports an error when the request fails', async () => {
    getNewsMock.mockRejectedValueOnce(new Error('failed'))

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual([])
    expect(result.current.isError).toBe(true)
  })
})
