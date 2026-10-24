import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '../api/newsApi'
import { useBookmarkedNews } from './useBookmarkedNews'

vi.mock('../api/newsApi', () => ({
  newsApi: { listBookmarks: vi.fn() },
}))

const listBookmarksMock = vi.mocked(newsApi.listBookmarks)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const buildItem = (id: string) => ({
  id,
  type: 'entry' as const,
  title: `Story ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-07-30T00:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Example Source' },
  is_paywalled: false,
  tag: null,
  vote: null,
  bookmarked: true,
})

describe('useBookmarkedNews', () => {
  beforeEach(() => {
    listBookmarksMock.mockReset()
  })

  it('starts in a loading state', () => {
    listBookmarksMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useBookmarkedNews(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.news).toEqual([])
    expect(result.current.total).toBe(0)
  })

  it('requests the first page with a page size of 10, oldest bookmark first', () => {
    listBookmarksMock.mockReturnValue(new Promise(() => {}))

    renderHook(() => useBookmarkedNews(), { wrapper: createWrapper() })

    expect(listBookmarksMock).toHaveBeenCalledWith('asc', 10, 0)
  })

  it('exposes the first page of news and the total count once the request resolves', async () => {
    const items = [buildItem('1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    listBookmarksMock.mockResolvedValueOnce({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useBookmarkedNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual(items)
    expect(result.current.total).toBe(1)
    expect(result.current.isError).toBe(false)
    expect(result.current.hasNextPage).toBe(false)
  })

  it('reports an error when the request fails', async () => {
    listBookmarksMock.mockRejectedValueOnce(new Error('failed'))

    const { result } = renderHook(() => useBookmarkedNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual([])
    expect(result.current.isError).toBe(true)
  })

  it('exposes hasNextPage when more items remain beyond the loaded page', async () => {
    const items = Array.from({ length: 10 }, (_, i) => buildItem(String(i)))
    // @ts-expect-error only the fields the hook reads are relevant here
    listBookmarksMock.mockResolvedValueOnce({
      data: { items, pagination: { total: 25, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useBookmarkedNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.hasNextPage).toBe(true)
  })

  it('fetches the next page at the next offset and appends it to the flattened list', async () => {
    const firstPage = Array.from({ length: 10 }, (_, i) => buildItem(String(i)))
    const secondPage = Array.from({ length: 5 }, (_, i) =>
      buildItem(String(i + 10)),
    )
    // @ts-expect-error only the fields the hook reads are relevant here
    listBookmarksMock.mockResolvedValueOnce({
      data: {
        items: firstPage,
        pagination: { total: 15, limit: 10, offset: 0 },
      },
    })

    const { result } = renderHook(() => useBookmarkedNews(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    // @ts-expect-error only the fields the hook reads are relevant here
    listBookmarksMock.mockResolvedValueOnce({
      data: {
        items: secondPage,
        pagination: { total: 15, limit: 10, offset: 10 },
      },
    })
    result.current.fetchNextPage()

    await waitFor(() => expect(result.current.news).toHaveLength(15))
    expect(listBookmarksMock).toHaveBeenLastCalledWith('asc', 10, 10)
    expect(result.current.news).toEqual([...firstPage, ...secondPage])
    expect(result.current.hasNextPage).toBe(false)
  })
})
