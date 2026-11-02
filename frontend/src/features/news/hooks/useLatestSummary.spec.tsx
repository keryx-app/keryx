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

const quota = {
  can_generate: true,
  used: 3,
  limit: 10,
  resets_at: '2026-12-01T00:00:00Z',
}

describe('useLatestSummary', () => {
  beforeEach(() => {
    getLatestSummaryMock.mockReset()
  })

  it('returns the fetched summary and quota', async () => {
    getLatestSummaryMock.mockResolvedValue({
      data: { summary, quota },
    } as never)

    const { result } = renderHook(() => useLatestSummary(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.summary).toEqual(summary))
    expect(result.current.quota).toEqual(quota)
  })

  it('returns a null summary with the quota when none exists yet', async () => {
    getLatestSummaryMock.mockResolvedValue({
      data: { summary: null, quota },
    } as never)

    const { result } = renderHook(() => useLatestSummary(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.quota).toEqual(quota))
    expect(result.current.summary).toBeNull()
  })

  it('surfaces a failure as isError', async () => {
    getLatestSummaryMock.mockRejectedValue(new Error('network down'))

    const { result } = renderHook(() => useLatestSummary(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.summary).toBeNull()
    expect(result.current.quota).toBeNull()
  })
})
