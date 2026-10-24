import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { summaryApi } from '../api/summaryApi'
import { useLatestSummary } from './useLatestSummary'

vi.mock('../api/summaryApi', () => ({
  summaryApi: {
    getLatestSummary: vi.fn(),
  },
}))

const getLatestSummaryMock = vi.mocked(summaryApi.getLatestSummary)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const summary = {
  id: 's1',
  status: 'completed' as const,
  window_start: '2026-09-20T00:00:00Z',
  window_end: '2026-09-20T12:00:00Z',
  error: null,
  created_at: '2026-09-20T12:00:00Z',
  completed_at: '2026-09-20T12:00:00Z',
  topics: [],
  is_stale: true,
  stale_reasons: ['age'],
}

describe('useLatestSummary', () => {
  beforeEach(() => {
    getLatestSummaryMock.mockReset()
  })

  it('returns the fetched summary', async () => {
    getLatestSummaryMock.mockResolvedValue({ data: summary } as never)

    const { result } = renderHook(() => useLatestSummary(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.summary).toEqual(summary))
  })

  it('returns null when no summary exists yet (404)', async () => {
    getLatestSummaryMock.mockRejectedValue(
      Object.assign(new Error('Not Found'), {
        isAxiosError: true,
        response: { status: 404 },
      }),
    )

    const { result } = renderHook(() => useLatestSummary(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.summary).toBeNull()
    expect(result.current.isError).toBe(false)
  })

  it('surfaces a non-404 failure as isError', async () => {
    getLatestSummaryMock.mockRejectedValue(new Error('boom'))

    const { result } = renderHook(() => useLatestSummary(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isError).toBe(true))
  })
})
