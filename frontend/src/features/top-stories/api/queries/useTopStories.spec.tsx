import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { AxiosResponse } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Period, TopStoriesOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { topStoriesApi } from '../topStoriesApi'
import { TOP_STORIES_STALE_TIME_MS, useTopStories } from './useTopStories'

vi.mock('../topStoriesApi', () => ({
  topStoriesApi: { listTopStories: vi.fn() },
}))

const listTopStoriesMock = vi.mocked(topStoriesApi.listTopStories)

const topStories = (period: Period): TopStoriesOut => ({
  period,
  window_start: '2026-11-25T09:00:00Z',
  window_end: '2026-11-26T09:00:00Z',
  items: [],
})

const setup = (initialPeriod: Period = 'day', initialPersonalized = true) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return {
    queryClient,
    ...renderHook(
      ({ period, personalized }) => useTopStories(period, personalized),
      {
        wrapper,
        initialProps: {
          period: initialPeriod,
          personalized: initialPersonalized,
        },
      },
    ),
  }
}

describe('useTopStories', () => {
  beforeEach(() => {
    listTopStoriesMock.mockReset()
    listTopStoriesMock.mockImplementation(
      async (period) =>
        ({ data: topStories(period ?? 'day') }) as AxiosResponse,
    )
  })

  it('fetches the top stories for the period', async () => {
    const { result } = setup('week')

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(listTopStoriesMock).toHaveBeenCalledWith('week', true)
    expect(result.current.topStories?.period).toBe('week')
    expect(result.current.isError).toBe(false)
  })

  it('caches each period under its own key', async () => {
    const { result, rerender, queryClient } = setup('day')
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    rerender({ period: 'month', personalized: true })
    await waitFor(() => expect(result.current.topStories?.period).toBe('month'))

    expect(
      queryClient.getQueryData([QueryKeys.TopStories, 'day', true]),
    ).toBeDefined()
    expect(
      queryClient.getQueryData([QueryKeys.TopStories, 'month', true]),
    ).toBeDefined()
  })

  it('fetches and caches the unpersonalized list separately', async () => {
    const { result, rerender, queryClient } = setup('day')
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    rerender({ period: 'day', personalized: false })

    await waitFor(() =>
      expect(listTopStoriesMock).toHaveBeenLastCalledWith('day', false),
    )
    await waitFor(() =>
      expect(
        queryClient.getQueryData([QueryKeys.TopStories, 'day', false]),
      ).toBeDefined(),
    )
  })

  it('reuses a cached period instead of refetching it', async () => {
    const { result, rerender } = setup('day')
    await waitFor(() => expect(result.current.isLoading).toBe(false))
    rerender({ period: 'week', personalized: true })
    await waitFor(() => expect(result.current.topStories?.period).toBe('week'))

    rerender({ period: 'day', personalized: true })

    expect(result.current.topStories?.period).toBe('day')
    expect(listTopStoriesMock).toHaveBeenCalledTimes(2)
  })

  it('keeps results fresh for a few minutes', () => {
    expect(TOP_STORIES_STALE_TIME_MS).toBe(5 * 60 * 1000)
  })

  it('reports an error and can retry', async () => {
    listTopStoriesMock.mockRejectedValueOnce(new Error('boom'))
    const { result } = setup('day')

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.topStories).toBeNull()

    await result.current.refetch()

    await waitFor(() => expect(result.current.isError).toBe(false))
    expect(result.current.topStories?.period).toBe('day')
  })
})
