import { renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useUserNews } from '../../hooks/useUserNews'
import { useNewsList } from './useNewsList'

vi.mock('../../hooks/useUserNews', () => ({
  useUserNews: vi.fn(),
}))

vi.mock('@/hooks/useIntersectionObserver', () => ({
  useIntersectionObserver: vi.fn(),
}))

const useUserNewsMock = vi.mocked(useUserNews)
const useIntersectionObserverMock = vi.mocked(useIntersectionObserver)

describe('useNewsList', () => {
  it('passes fetchNextPage as the intersection callback, enabled when there is a next page and none is already loading', () => {
    const fetchNextPage = vi.fn()
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: true,
      fetchNextPage,
    })
    const sentinelRef = { current: null }
    useIntersectionObserverMock.mockReturnValue(sentinelRef)

    const { result } = renderHook(() => useNewsList())

    expect(useIntersectionObserverMock).toHaveBeenCalledWith({
      onIntersect: fetchNextPage,
      enabled: true,
    })
    expect(result.current.sentinelRef).toBe(sentinelRef)
  })

  it('disables the intersection observer while a next page is already loading', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: true,
      isError: false,
      hasNextPage: true,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    renderHook(() => useNewsList())

    expect(useIntersectionObserverMock).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: false }),
    )
  })

  it('disables the intersection observer once there is no next page', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    renderHook(() => useNewsList())

    expect(useIntersectionObserverMock).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: false }),
    )
  })

  it('forwards the news, loading, and error state from useUserNews', () => {
    useUserNewsMock.mockReturnValue({
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: '2026-08-03T00:00:00Z',
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
        },
      ],
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useNewsList())

    expect(result.current.news).toHaveLength(1)
    expect(result.current.isLoading).toBe(false)
    expect(result.current.isError).toBe(false)
  })

  it('reports isRefetching while a background refetch runs over already-loaded news', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: true,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useNewsList())

    expect(result.current.isRefetching).toBe(true)
  })

  it('does not report isRefetching during the first load', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: true,
      isFetching: true,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useNewsList())

    expect(result.current.isRefetching).toBe(false)
  })

  it('does not report isRefetching when nothing is being fetched', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useNewsList())

    expect(result.current.isRefetching).toBe(false)
  })
})
