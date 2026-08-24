import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { adminApi } from '../../api/adminApi'
import { useIngestStatsPanel } from './useIngestStatsPanel'

vi.mock('../../api/adminApi', () => ({
  adminApi: { adminGetTaggingHealth: vi.fn() },
}))

const adminGetTaggingHealthMock = vi.mocked(adminApi.adminGetTaggingHealth)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return wrapper
}

describe('useIngestStatsPanel', () => {
  beforeEach(() => {
    adminGetTaggingHealthMock.mockReset()
    // @ts-expect-error only the fields the hook reads are relevant here
    adminGetTaggingHealthMock.mockResolvedValue({
      data: {
        start_date: '2026-07-21',
        end_date: '2026-08-20',
        distribution: [],
        uncategorized_count: 0,
      },
    })
  })

  it('fetches tagging health with no date filters on mount', async () => {
    renderHook(() => useIngestStatsPanel(), { wrapper: createWrapper() })

    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        undefined,
        undefined,
        undefined,
        undefined,
      ),
    )
  })

  it('refetches with the selected start and end dates', async () => {
    const { result } = renderHook(() => useIngestStatsPanel(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(adminGetTaggingHealthMock).toHaveBeenCalled())
    adminGetTaggingHealthMock.mockClear()

    act(() => {
      result.current.setStartDate('2026-08-01')
      result.current.setEndDate('2026-08-15')
    })

    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        '2026-08-01',
        '2026-08-15',
        undefined,
        undefined,
      ),
    )
  })

  it('clears the date filters and refetches the default range when reset is called', async () => {
    const { result } = renderHook(() => useIngestStatsPanel(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(adminGetTaggingHealthMock).toHaveBeenCalled())

    act(() => {
      result.current.setStartDate('2026-08-01')
      result.current.setEndDate('2026-08-15')
    })
    await waitFor(() => expect(result.current.startDate).toBe('2026-08-01'))

    adminGetTaggingHealthMock.mockClear()

    act(() => {
      result.current.reset()
    })

    expect(result.current.startDate).toBe('')
    expect(result.current.endDate).toBe('')
    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        undefined,
        undefined,
        undefined,
        undefined,
      ),
    )
  })

  it('exposes the resolved date range and distribution once loaded', async () => {
    adminGetTaggingHealthMock.mockReset()
    // @ts-expect-error only the fields the hook reads are relevant here
    adminGetTaggingHealthMock.mockResolvedValue({
      data: {
        start_date: '2026-07-21',
        end_date: '2026-08-20',
        distribution: [
          {
            tag_id: 't1',
            tag_title: 'Football',
            category_id: 'c1',
            category_name: 'Sports',
            count: 5,
            category_percentage: 62.5,
          },
        ],
        uncategorized_count: 3,
      },
    })

    const { result } = renderHook(() => useIngestStatsPanel(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))

    expect(result.current.resolvedStartDate).toBe('2026-07-21')
    expect(result.current.resolvedEndDate).toBe('2026-08-20')
    expect(result.current.uncategorizedCount).toBe(3)
    expect(result.current.distribution).toEqual([
      {
        tag_id: 't1',
        tag_title: 'Football',
        category_id: 'c1',
        category_name: 'Sports',
        count: 5,
        category_percentage: 62.5,
      },
    ])
  })

  it('sorts ascending on the first toggle of a field, then descending on the next', async () => {
    const { result } = renderHook(() => useIngestStatsPanel(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(adminGetTaggingHealthMock).toHaveBeenCalled())
    adminGetTaggingHealthMock.mockClear()

    act(() => {
      result.current.toggleSort('count')
    })
    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        undefined,
        undefined,
        'count',
        'asc',
      ),
    )
    expect(result.current.sortBy).toBe('count')
    expect(result.current.sortDir).toBe('asc')

    adminGetTaggingHealthMock.mockClear()
    act(() => {
      result.current.toggleSort('count')
    })
    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        undefined,
        undefined,
        'count',
        'desc',
      ),
    )
    expect(result.current.sortDir).toBe('desc')
  })

  it('sorts by category_percentage when toggled', async () => {
    const { result } = renderHook(() => useIngestStatsPanel(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(adminGetTaggingHealthMock).toHaveBeenCalled())
    adminGetTaggingHealthMock.mockClear()

    act(() => {
      result.current.toggleSort('category_percentage')
    })

    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        undefined,
        undefined,
        'category_percentage',
        'asc',
      ),
    )
    expect(result.current.sortBy).toBe('category_percentage')
    expect(result.current.sortDir).toBe('asc')
  })

  it('resets to ascending when switching to a different sort field', async () => {
    const { result } = renderHook(() => useIngestStatsPanel(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(adminGetTaggingHealthMock).toHaveBeenCalled())

    act(() => {
      result.current.toggleSort('count')
    })
    await waitFor(() => expect(result.current.sortBy).toBe('count'))

    adminGetTaggingHealthMock.mockClear()
    act(() => {
      result.current.toggleSort('category_percentage')
    })

    await waitFor(() =>
      expect(adminGetTaggingHealthMock).toHaveBeenCalledWith(
        undefined,
        undefined,
        'category_percentage',
        'asc',
      ),
    )
    expect(result.current.sortBy).toBe('category_percentage')
    expect(result.current.sortDir).toBe('asc')
  })
})
