import { renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { useIntersectionObserver } from '@/hooks/useIntersectionObserver'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { useBookmarkedNewsList } from './useBookmarkedNewsList'

vi.mock('../../hooks/useBookmarkedNews', () => ({
  useBookmarkedNews: vi.fn(),
}))

vi.mock('@/hooks/useIntersectionObserver', () => ({
  useIntersectionObserver: vi.fn(),
}))

const useBookmarkedNewsMock = vi.mocked(useBookmarkedNews)
const useIntersectionObserverMock = vi.mocked(useIntersectionObserver)

describe('useBookmarkedNewsList', () => {
  it('passes fetchNextPage as the intersection callback, enabled when there is a next page and none is already loading', () => {
    const fetchNextPage = vi.fn()
    useBookmarkedNewsMock.mockReturnValue({
      news: [],
      total: 0,
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: true,
      fetchNextPage,
    })
    const sentinelRef = { current: null }
    useIntersectionObserverMock.mockReturnValue(sentinelRef)

    const { result } = renderHook(() => useBookmarkedNewsList())

    expect(useIntersectionObserverMock).toHaveBeenCalledWith({
      onIntersect: fetchNextPage,
      enabled: true,
    })
    expect(result.current.sentinelRef).toBe(sentinelRef)
  })

  it('disables the intersection observer while a next page is already loading', () => {
    useBookmarkedNewsMock.mockReturnValue({
      news: [],
      total: 0,
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: true,
      isError: false,
      hasNextPage: true,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    renderHook(() => useBookmarkedNewsList())

    expect(useIntersectionObserverMock).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: false }),
    )
  })

  it('disables the intersection observer once there is no next page', () => {
    useBookmarkedNewsMock.mockReturnValue({
      news: [],
      total: 0,
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    renderHook(() => useBookmarkedNewsList())

    expect(useIntersectionObserverMock).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: false }),
    )
  })

  it('forwards the news, loading, and error state from useBookmarkedNews', () => {
    useBookmarkedNewsMock.mockReturnValue({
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
          bookmarked: true,
        },
      ],
      total: 1,
      isLoading: false,
      isFetching: false,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useBookmarkedNewsList())

    expect(result.current.news).toHaveLength(1)
    expect(result.current.isLoading).toBe(false)
    expect(result.current.isError).toBe(false)
  })

  it('reports isRefetching while a background refetch runs over already-loaded bookmarks', () => {
    useBookmarkedNewsMock.mockReturnValue({
      news: [],
      total: 0,
      isLoading: false,
      isFetching: true,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useBookmarkedNewsList())

    expect(result.current.isRefetching).toBe(true)
  })

  it('does not report isRefetching during the first load', () => {
    useBookmarkedNewsMock.mockReturnValue({
      news: [],
      total: 0,
      isLoading: true,
      isFetching: true,
      isFetchingNextPage: false,
      isError: false,
      hasNextPage: false,
      fetchNextPage: vi.fn(),
    })
    useIntersectionObserverMock.mockReturnValue({ current: null })

    const { result } = renderHook(() => useBookmarkedNewsList())

    expect(result.current.isRefetching).toBe(false)
  })
})
