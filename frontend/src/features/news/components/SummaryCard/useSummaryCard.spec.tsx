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

class FakeEventSource {
  static instances: FakeEventSource[] = []
  onmessage: (() => void) | null = null
  onopen: (() => void) | null = null
  closed = false

  constructor(public url: string) {
    FakeEventSource.instances.push(this)
  }

  close() {
    this.closed = true
  }
}

const completedSummary = {
  ...pendingSummary,
  status: 'completed' as const,
  topics: [
    {
      id: 't1',
      position: 0,
      tag: {
        id: 'tag-1',
        title: 'Motorsport',
        category: { id: 'c1', name: 'Sport' },
      },
      text: 'Norris took pole.',
      sources_count: 1,
    },
  ],
}

const quota = {
  can_generate: true,
  used: 3,
  limit: 10,
  resets_at: '2026-12-01T00:00:00Z',
}

const latest = (summary: unknown) => ({ data: { summary, quota } })

describe('useSummaryCard', () => {
  beforeEach(() => {
    getLatestSummaryMock.mockReset()
    createSummaryMock.mockReset()
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
  })

  it('starts in a loading state', () => {
    getLatestSummaryMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.summary).toBeNull()
  })

  it('returns a null summary and the quota when none exists yet', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(null))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.summary).toBeNull()
    expect(result.current.isError).toBe(false)
    expect(result.current.quota).toEqual(quota)
  })

  it('surfaces a failure as isError', async () => {
    getLatestSummaryMock.mockRejectedValueOnce(new Error('network down'))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.isError).toBe(true)
  })

  it('returns the fetched summary', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(pendingSummary))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.summary).toEqual(pendingSummary))
  })

  it('seeds the cache with the pending summary generate() returns', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(null))
    // @ts-expect-error only the fields the hook reads are relevant here
    createSummaryMock.mockResolvedValueOnce({ data: pendingSummary })

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValue(latest(pendingSummary))
    result.current.generate()

    await waitFor(() => expect(result.current.summary).toEqual(pendingSummary))
  })

  it('exposes isTriggering while the generate call is in flight', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(null))
    createSummaryMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    result.current.generate()

    await waitFor(() => expect(result.current.isTriggering).toBe(true))
  })

  it('opens an EventSource while pending', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(pendingSummary))

    renderHook(() => useSummaryCard(), { wrapper: createWrapper() })

    await waitFor(() => expect(FakeEventSource.instances).toHaveLength(1))
    expect(FakeEventSource.instances[0].url).toBe('/api/summaries/subscribe')
  })

  it('does not open an EventSource when there is no summary yet', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(null))

    renderHook(() => useSummaryCard(), { wrapper: createWrapper() })

    await waitFor(() => expect(getLatestSummaryMock).toHaveBeenCalledTimes(1))
    expect(FakeEventSource.instances).toHaveLength(0)
  })

  it('invalidates the summary query when a message arrives', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(pendingSummary))
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(completedSummary))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(FakeEventSource.instances).toHaveLength(1))

    FakeEventSource.instances[0].onmessage?.()

    await waitFor(() =>
      expect(result.current.summary).toEqual(completedSummary),
    )
  })

  it('closes the EventSource once the summary leaves pending', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(pendingSummary))

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(FakeEventSource.instances).toHaveLength(1))
    const opened = FakeEventSource.instances[0]

    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(completedSummary))
    opened.onmessage?.()

    await waitFor(() =>
      expect(result.current.summary?.status).toBe('completed'),
    )
    expect(opened.closed).toBe(true)
  })

  it('refetches the latest summary and quota after generating', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(null))
    // @ts-expect-error only the fields the hook reads are relevant here
    createSummaryMock.mockResolvedValueOnce({ data: pendingSummary })

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValue({
      data: { summary: pendingSummary, quota: { ...quota, used: 4 } },
    })
    result.current.generate()

    await waitFor(() => expect(result.current.quota?.used).toBe(4))
  })

  it('refetches the quota when generating is rejected at the limit', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValueOnce(latest(null))
    createSummaryMock.mockRejectedValueOnce(
      Object.assign(new Error('Too Many Requests'), {
        isAxiosError: true,
        response: { status: 429 },
      }),
    )

    const { result } = renderHook(() => useSummaryCard(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    // @ts-expect-error only the fields the hook reads are relevant here
    getLatestSummaryMock.mockResolvedValue({
      data: {
        summary: null,
        quota: { ...quota, can_generate: false, used: 10 },
      },
    })
    result.current.generate()

    await waitFor(() => expect(result.current.quota?.can_generate).toBe(false))
  })
})
