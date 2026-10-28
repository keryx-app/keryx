import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { NewsEntryOut, PaginatedNewsOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../../api/newsApi'
import { useBookmarkButton } from './useBookmarkButton'

vi.mock('../../api/newsApi', () => ({
  newsApi: { createBookmark: vi.fn(), deleteBookmark: vi.fn() },
}))

const createBookmarkMock = vi.mocked(newsApi.createBookmark)
const deleteBookmarkMock = vi.mocked(newsApi.deleteBookmark)

const entry = (id: string, bookmarked: boolean): NewsEntryOut => ({
  id,
  title: `Story ${id}`,
  url: `https://example.com/${id}`,
  date: '2026-08-01T00:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  bookmarked,
})

const page = (
  entries: NewsEntryOut[],
  total = entries.length,
): InfiniteData<PaginatedNewsOut> => ({
  pageParams: [0],
  pages: [
    {
      items: entries.map((e) => ({ ...e, type: 'entry' as const })),
      pagination: { total, limit: 10, offset: 0 },
    },
  ],
})

// useUserNews caches under [QueryKeys.News, tagId, hidePaywalled], never the
// bare [QueryKeys.News] -- seeding both the "All" and a filtered variant
// catches a hook that only patches the bare key and silently no-ops against
// the real cache. The Bookmarked tab (useBookmarkedNews) has its own
// [QueryKeys.Bookmarks] cache, which the toggle must keep in step too.
const setup = ({
  bookmarked,
  bookmarks,
}: {
  bookmarked: boolean
  bookmarks?: InfiniteData<PaginatedNewsOut>
}) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const target = entry('e1', bookmarked)
  queryClient.setQueryData([QueryKeys.News, undefined], page([target]))
  queryClient.setQueryData([QueryKeys.News, 'tag-1'], page([target]))
  if (bookmarks) queryClient.setQueryData([QueryKeys.Bookmarks], bookmarks)
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { result } = renderHook(() => useBookmarkButton({ entry: target }), {
    wrapper,
  })
  return { result, queryClient }
}

const newsBookmarked = (
  queryClient: QueryClient,
  tagId: string | undefined = undefined,
) => {
  const data = queryClient.getQueryData<InfiniteData<PaginatedNewsOut>>([
    QueryKeys.News,
    tagId,
  ])
  const [item] = data!.pages[0].items
  return item.type === 'group' ? undefined : item.bookmarked
}

const bookmarkIds = (queryClient: QueryClient) =>
  queryClient
    .getQueryData<InfiniteData<PaginatedNewsOut>>([QueryKeys.Bookmarks])!
    .pages.flatMap((p) => p.items.map((item) => item.id))

const bookmarkTotal = (queryClient: QueryClient) =>
  queryClient.getQueryData<InfiniteData<PaginatedNewsOut>>([
    QueryKeys.Bookmarks,
  ])!.pages[0].pagination.total

describe('useBookmarkButton', () => {
  beforeEach(() => {
    createBookmarkMock.mockReset()
    deleteBookmarkMock.mockReset()
    // @ts-expect-error only the promise resolution matters here
    createBookmarkMock.mockResolvedValue({ data: { news_entry_id: 'e1' } })
    // @ts-expect-error only the promise resolution matters here
    deleteBookmarkMock.mockResolvedValue({ data: undefined })
  })

  it('reflects the entry bookmarked state', () => {
    const { result } = setup({
      bookmarked: true,
      bookmarks: page([entry('e1', true)]),
    })

    expect(result.current.isBookmarked).toBe(true)
  })

  it('treats an entry without a bookmarked field as not bookmarked', () => {
    const queryClient = new QueryClient()
    const withoutField = { ...entry('e1', false), bookmarked: undefined }
    const { result } = renderHook(
      () => useBookmarkButton({ entry: withoutField }),
      {
        wrapper: ({ children }: { children: ReactNode }) => (
          <QueryClientProvider client={queryClient}>
            {children}
          </QueryClientProvider>
        ),
      },
    )

    expect(result.current.isBookmarked).toBe(false)
  })

  it('on add, patches the feed and appends to a fully loaded Bookmarked list', async () => {
    const { result, queryClient } = setup({
      bookmarked: false,
      bookmarks: page([entry('old', true)]),
    })

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(newsBookmarked(queryClient)).toBe(true))
    expect(newsBookmarked(queryClient, 'tag-1')).toBe(true)
    expect(bookmarkIds(queryClient)).toEqual(['old', 'e1'])
    expect(bookmarkTotal(queryClient)).toBe(2)
    expect(createBookmarkMock).toHaveBeenCalledWith('e1')
    expect(deleteBookmarkMock).not.toHaveBeenCalled()
  })

  it('on remove, patches the feed and drops the row from the Bookmarked list', async () => {
    const { result, queryClient } = setup({
      bookmarked: true,
      bookmarks: page([entry('old', true), entry('e1', true)]),
    })

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(newsBookmarked(queryClient)).toBe(false))
    expect(newsBookmarked(queryClient, 'tag-1')).toBe(false)
    expect(bookmarkIds(queryClient)).toEqual(['old'])
    expect(bookmarkTotal(queryClient)).toBe(1)
    expect(deleteBookmarkMock).toHaveBeenCalledWith('e1')
    expect(createBookmarkMock).not.toHaveBeenCalled()
  })

  it('rolls both caches back when the request fails', async () => {
    deleteBookmarkMock.mockRejectedValueOnce(new Error('boom'))
    const { result, queryClient } = setup({
      bookmarked: true,
      bookmarks: page([entry('e1', true)]),
    })

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(deleteBookmarkMock).toHaveBeenCalled())
    await waitFor(() => expect(newsBookmarked(queryClient)).toBe(true))
    expect(bookmarkIds(queryClient)).toEqual(['e1'])
    expect(bookmarkTotal(queryClient)).toBe(1)
  })

  it('never invalidates, so neither list refetches', async () => {
    const { result, queryClient } = setup({
      bookmarked: true,
      bookmarks: page([entry('e1', true)]),
    })
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(deleteBookmarkMock).toHaveBeenCalled())
    await waitFor(() => expect(queryClient.isMutating()).toBe(0))
    expect(invalidateSpy).not.toHaveBeenCalled()
  })

  it('invalidates the Bookmarked list when it had no data yet, and still patches the feed', async () => {
    // An early click cancels the Bookmarked tab's first fetch, leaving it
    // with no data and nothing to refetch it.
    const { result, queryClient } = setup({ bookmarked: false })
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(createBookmarkMock).toHaveBeenCalled())
    await waitFor(() => expect(queryClient.isMutating()).toBe(0))
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: [QueryKeys.Bookmarks],
    })
    expect(newsBookmarked(queryClient)).toBe(true)
    expect(newsBookmarked(queryClient, 'tag-1')).toBe(true)
  })
})
