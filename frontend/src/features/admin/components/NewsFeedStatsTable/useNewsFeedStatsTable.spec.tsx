import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { adminApi } from '../../api/adminApi'
import { useNewsFeedStatsTable } from './useNewsFeedStatsTable'

vi.mock('../../api/adminApi', () => ({
  adminApi: { adminListNewsFeeds: vi.fn() },
}))

const adminListNewsFeedsMock = vi.mocked(adminApi.adminListNewsFeeds)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return wrapper
}

describe('useNewsFeedStatsTable', () => {
  beforeEach(() => {
    adminListNewsFeedsMock.mockReset()
  })

  it('returns an empty list while the request is loading', () => {
    adminListNewsFeedsMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useNewsFeedStatsTable(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.newsFeeds).toEqual([])
  })

  it('exposes the news feeds once loaded', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    adminListNewsFeedsMock.mockResolvedValue({
      data: {
        news_feeds: [
          {
            id: 's1',
            name: 'Reuters',
            feed_url: 'https://reuters.example/feed',
            feed_type: 'rss',
            stats: { total_ingested: 120, ingested_last_24h: 8 },
          },
        ],
      },
    })

    const { result } = renderHook(() => useNewsFeedStatsTable(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))

    expect(result.current.newsFeeds).toEqual([
      {
        id: 's1',
        name: 'Reuters',
        feed_url: 'https://reuters.example/feed',
        feed_type: 'rss',
        stats: { total_ingested: 120, ingested_last_24h: 8 },
      },
    ])
  })

  it('reports an error state when the request fails', async () => {
    adminListNewsFeedsMock.mockRejectedValue(new Error('network error'))

    const { result } = renderHook(() => useNewsFeedStatsTable(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isError).toBe(true))
  })

  it('fetches without sort params on mount', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    adminListNewsFeedsMock.mockResolvedValue({ data: { news_feeds: [] } })

    renderHook(() => useNewsFeedStatsTable(), { wrapper: createWrapper() })

    await waitFor(() =>
      expect(adminListNewsFeedsMock).toHaveBeenCalledWith(undefined, undefined),
    )
  })

  it('sorts ascending on the first toggle of a field, then descending on the next', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    adminListNewsFeedsMock.mockResolvedValue({ data: { news_feeds: [] } })

    const { result } = renderHook(() => useNewsFeedStatsTable(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(adminListNewsFeedsMock).toHaveBeenCalled())
    adminListNewsFeedsMock.mockClear()

    act(() => {
      result.current.toggleSort('total_ingested')
    })
    await waitFor(() =>
      expect(adminListNewsFeedsMock).toHaveBeenCalledWith(
        'total_ingested',
        'asc',
      ),
    )
    expect(result.current.sortBy).toBe('total_ingested')
    expect(result.current.sortDir).toBe('asc')

    adminListNewsFeedsMock.mockClear()
    act(() => {
      result.current.toggleSort('total_ingested')
    })
    await waitFor(() =>
      expect(adminListNewsFeedsMock).toHaveBeenCalledWith(
        'total_ingested',
        'desc',
      ),
    )
    expect(result.current.sortDir).toBe('desc')
  })

  it('resets to ascending when switching to a different sort field', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    adminListNewsFeedsMock.mockResolvedValue({ data: { news_feeds: [] } })

    const { result } = renderHook(() => useNewsFeedStatsTable(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(adminListNewsFeedsMock).toHaveBeenCalled())

    act(() => {
      result.current.toggleSort('total_ingested')
    })
    await waitFor(() => expect(result.current.sortBy).toBe('total_ingested'))

    adminListNewsFeedsMock.mockClear()
    act(() => {
      result.current.toggleSort('ingested_last_24h')
    })

    await waitFor(() =>
      expect(adminListNewsFeedsMock).toHaveBeenCalledWith(
        'ingested_last_24h',
        'asc',
      ),
    )
    expect(result.current.sortBy).toBe('ingested_last_24h')
    expect(result.current.sortDir).toBe('asc')
  })
})
