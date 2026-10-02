import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '../api/newsApi'
import { useUserNews } from './useUserNews'

vi.mock('../api/newsApi', () => ({
  newsApi: { listNews: vi.fn() },
}))

vi.mock('@tanstack/react-router', () => ({
  useSearch: vi.fn(),
}))

const listNewsMock = vi.mocked(newsApi.listNews)
const useSearchMock = vi.mocked(useSearch)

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
  bookmarked: false,
})

describe('useUserNews', () => {
  beforeEach(() => {
    listNewsMock.mockReset()
    useSearchMock.mockReturnValue({ tagId: undefined })
  })

  it('starts in a loading state', () => {
    listNewsMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    expect(result.current.news).toEqual([])
  })

  it('requests the first page with a page size of 10 and no tag filter by default', () => {
    listNewsMock.mockReturnValue(new Promise(() => {}))

    renderHook(() => useUserNews(), { wrapper: createWrapper() })

    expect(listNewsMock).toHaveBeenCalledWith(undefined, 10, 0)
  })

  it('passes the tagId from the URL search params through to listNews', () => {
    useSearchMock.mockReturnValue({ tagId: 't1' })
    listNewsMock.mockReturnValue(new Promise(() => {}))

    renderHook(() => useUserNews(), { wrapper: createWrapper() })

    expect(listNewsMock).toHaveBeenCalledWith('t1', 10, 0)
  })

  it('exposes the first page of news once the request resolves', async () => {
    const items = [buildItem('1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    listNewsMock.mockResolvedValueOnce({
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
    listNewsMock.mockRejectedValueOnce(new Error('failed'))

    const { result } = renderHook(() => useUserNews(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual([])
    expect(result.current.isError).toBe(true)
  })

  it('fetches the next page at the next offset and appends it to the flattened list', async () => {
    const firstPage = Array.from({ length: 10 }, (_, i) => buildItem(String(i)))
    const secondPage = Array.from({ length: 5 }, (_, i) =>
      buildItem(String(i + 10)),
    )
    // @ts-expect-error only the fields the hook reads are relevant here
    listNewsMock.mockResolvedValueOnce({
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
    listNewsMock.mockResolvedValueOnce({
      data: {
        items: secondPage,
        pagination: { total: 15, limit: 10, offset: 10 },
      },
    })
    result.current.fetchNextPage()

    await waitFor(() => expect(result.current.news).toHaveLength(15))
    expect(listNewsMock).toHaveBeenLastCalledWith(undefined, 10, 10)
  })

  it('keys the query by tagId so switching topics resets pagination to a fresh page 1', async () => {
    const footballItems = [buildItem('football-1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    listNewsMock.mockResolvedValueOnce({
      data: {
        items: footballItems,
        pagination: { total: 1, limit: 10, offset: 0 },
      },
    })
    useSearchMock.mockReturnValue({ tagId: 't1' })
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    )

    const { result, rerender } = renderHook(() => useUserNews(), { wrapper })
    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.news).toEqual(footballItems)

    const aiItems = [buildItem('ai-1')]
    // @ts-expect-error only the fields the hook reads are relevant here
    listNewsMock.mockResolvedValueOnce({
      data: { items: aiItems, pagination: { total: 1, limit: 10, offset: 0 } },
    })
    useSearchMock.mockReturnValue({ tagId: 't2' })
    rerender()

    await waitFor(() => expect(result.current.news).toEqual(aiItems))
    expect(listNewsMock).toHaveBeenLastCalledWith('t2', 10, 0)
  })
})
