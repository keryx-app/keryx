import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import {
  focusManager,
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '../api/newsApi'
import { useUserNews } from './useUserNews'

vi.mock('../api/newsApi', () => ({
  newsApi: { listNews: vi.fn() },
}))

const getNewsMock = vi.mocked(newsApi.listNews)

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
  news_source: { id: 's1', name: 'Example Source' },
  tag: null,
  vote: null,
})

describe('useUserNews', () => {
  beforeEach(() => {
    getNewsMock.mockReset()
  })

  afterEach(() => {
    vi.useRealTimers()
    focusManager.setFocused(undefined)
  })

  it('starts in a loading state', () => {
    getNewsMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.news).toEqual([])
  })

  it('requests the first page with a page size of 10', () => {
    getNewsMock.mockReturnValue(new Promise(() => {}))

    renderHook(() => useUserNews(), { wrapper: createWrapper() })

    expect(getNewsMock).toHaveBeenCalledWith(10, 0)
  })

  it('exposes the first page of news once the request resolves', async () => {
    const items = [buildItem('1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValueOnce({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual(items)
    expect(result.current.isError).toBe(false)
    expect(result.current.hasNextPage).toBe(false)
  })

  it('reports an error when the request fails', async () => {
    getNewsMock.mockRejectedValueOnce(new Error('failed'))

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual([])
    expect(result.current.isError).toBe(true)
  })

  it('exposes hasNextPage when more items remain beyond the loaded page', async () => {
    const items = Array.from({ length: 10 }, (_, i) => buildItem(String(i)))
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValueOnce({
      data: { items, pagination: { total: 25, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useUserNews(), {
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
    getNewsMock.mockResolvedValueOnce({
      data: {
        items: firstPage,
        pagination: { total: 15, limit: 10, offset: 0 },
      },
    })

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValueOnce({
      data: {
        items: secondPage,
        pagination: { total: 15, limit: 10, offset: 10 },
      },
    })
    result.current.fetchNextPage()

    await waitFor(() => expect(result.current.news).toHaveLength(15))
    expect(getNewsMock).toHaveBeenLastCalledWith(10, 10)
    expect(result.current.news).toEqual([...firstPage, ...secondPage])
    expect(result.current.hasNextPage).toBe(false)
  })

  it('reports isFetchingNextPage while fetching the next page, without flagging isFetching', async () => {
    const firstPage = Array.from({ length: 10 }, (_, i) => buildItem(String(i)))
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValueOnce({
      data: {
        items: firstPage,
        pagination: { total: 15, limit: 10, offset: 0 },
      },
    })

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    type ListNewsResult = Awaited<ReturnType<typeof getNewsMock>>
    let resolveNextPage!: (value: ListNewsResult) => void
    getNewsMock.mockReturnValueOnce(
      new Promise<ListNewsResult>((resolve) => {
        resolveNextPage = resolve
      }),
    )
    result.current.fetchNextPage()

    await waitFor(() => expect(result.current.isFetchingNextPage).toBe(true))
    expect(result.current.isFetching).toBe(false)

    // @ts-expect-error only the fields the hook reads are relevant here
    resolveNextPage({
      data: { items: [], pagination: { total: 15, limit: 10, offset: 10 } },
    })
    await waitFor(() => expect(result.current.isFetchingNextPage).toBe(false))
  })

  it('reports isFetching while a refetch is in flight after invalidation, without flagging isLoading or isFetchingNextPage', async () => {
    const items = [buildItem('1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValueOnce({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    )

    const { result } = renderHook(() => useUserNews(), { wrapper })
    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.isFetching).toBe(false)

    type ListNewsResult = Awaited<ReturnType<typeof getNewsMock>>
    let resolveRefetch!: (value: ListNewsResult) => void
    getNewsMock.mockReturnValueOnce(
      new Promise<ListNewsResult>((resolve) => {
        resolveRefetch = resolve
      }),
    )
    queryClient.invalidateQueries({ queryKey: ['news'] })

    await waitFor(() => expect(result.current.isFetching).toBe(true))
    expect(result.current.isLoading).toBe(false)
    expect(result.current.isFetchingNextPage).toBe(false)

    // @ts-expect-error only the fields the hook reads are relevant here
    resolveRefetch({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })
    await waitFor(() => expect(result.current.isFetching).toBe(false))
  })

  it('does not refetch on window focus while the data is still fresh', async () => {
    const items = [buildItem('1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValue({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(getNewsMock).toHaveBeenCalledTimes(1)

    act(() => focusManager.setFocused(false))
    act(() => focusManager.setFocused(true))

    await waitFor(() => expect(result.current.isFetching).toBe(false))
    expect(getNewsMock).toHaveBeenCalledTimes(1)
  })

  it('refetches on window focus once the data has gone stale', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const items = [buildItem('1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    getNewsMock.mockResolvedValue({
      data: { items, pagination: { total: 1, limit: 10, offset: 0 } },
    })

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(getNewsMock).toHaveBeenCalledTimes(1)

    await act(async () => {
      vi.advanceTimersByTime(61_000)
    })
    act(() => focusManager.setFocused(false))
    act(() => focusManager.setFocused(true))

    await waitFor(() => expect(getNewsMock).toHaveBeenCalledTimes(2))
  })
})
