import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { summaryApi } from '../../api/summaryApi'
import { useSummaryCard } from './useSummaryCard'

vi.mock('../../api/summaryApi', () => ({
  summaryApi: {
    getLatestSummary: vi.fn(),
    createSummary: vi.fn(),
  },
}))

const getLatestSummaryMock = vi.mocked(summaryApi.getLatestSummary)
const createSummaryMock = vi.mocked(summaryApi.createSummary)

const notFoundError = () =>
  Object.assign(new Error('Not Found'), {
    isAxiosError: true,
    response: { status: 404 },
  })

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const pendingSummary = {
  id: 's1',
  status: 'pending' as const,
  window_start: '2026-09-20T00:00:00Z',
  window_end: '2026-09-20T12:00:00Z',
  error: null,
  created_at: '2026-09-20T12:00:00Z',
  completed_at: null,
  topics: [],
  is_stale: false,
  stale_reasons: [],
}

describe('useSummaryCard', () => {
  beforeEach(() => {
    getLatestSummaryMock.mockReset()
    createSummaryMock.mockReset()
  })

  it('starts in a loading state', () => {
    getLatestSummaryMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.summary).toBeNull()
  })

  it('returns null when no summary exists yet (404)', async () => {
    getLatestSummaryMock.mockRejectedValueOnce(notFoundError())

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.summary).toBeNull()
    expect(result.current.isError).toBe(false)
  })

  it('surfaces a non-404 failure as isError', async () => {
    getLatestSummaryMock.mockRejectedValueOnce(new Error('network down'))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.isError).toBe(true)
  })

  it('returns the fetched summary', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce({ data: pendingSummary })

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.summary).toEqual(pendingSummary))
  })

  it('seeds the cache with the pending summary generate() returns', async () => {
    getLatestSummaryMock.mockRejectedValueOnce(notFoundError())
    // @ts-expect-error only the fields the hook reads are relevant here
    createSummaryMock.mockResolvedValueOnce({ data: pendingSummary })

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    result.current.generate()

    await waitFor(() => expect(result.current.summary).toEqual(pendingSummary))
  })

  it('exposes isTriggering while the generate call is in flight', async () => {
    getLatestSummaryMock.mockRejectedValueOnce(notFoundError())
    createSummaryMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    result.current.generate()

    await waitFor(() => expect(result.current.isTriggering).toBe(true))
  })
})
