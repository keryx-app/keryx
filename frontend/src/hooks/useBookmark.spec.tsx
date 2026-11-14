import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '@/api/news'
import type { BriefingOut, NewsEntryOut, PaginatedNewsOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { useBookmark } from './useBookmark'

vi.mock('@/api/news', () => ({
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

// A minimal cached briefing: only the fields the bookmark hook touches.
const briefingWith = (entryId: string, bookmarked: boolean) =>
  ({
    id: 'b1',
    window_start: '2026-11-12T18:20:00Z',
    window_end: '2026-11-13T09:00:00Z',
    opened_at: null,
    new_count: 0,
    remaining_count: 0,
    items: [{ representative_entry_id: entryId, bookmarked }],
  }) as unknown as BriefingOut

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
  const { result } = renderHook(
    () =>
      useBookmark({
        entryId: target.id,
        bookmarked: target.bookmarked ?? false,
        entry: target,
      }),
    { wrapper },
  )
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

describe('useBookmark', () => {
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
      () =>
        useBookmark({
          entryId: withoutField.id,
          bookmarked: false,
          entry: withoutField,
        }),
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

  describe('without a full entry (a briefing item)', () => {
    const briefingSetup = ({
      bookmarked,
      bookmarks,
    }: {
      bookmarked: boolean
      bookmarks?: InfiniteData<PaginatedNewsOut>
    }) => {
      const queryClient = new QueryClient({
        defaultOptions: {
          queries: { retry: false },
          mutations: { retry: false },
        },
      })
      queryClient.setQueryData(
        [QueryKeys.Briefing],
        briefingWith('e1', bookmarked),
      )
      if (bookmarks) queryClient.setQueryData([QueryKeys.Bookmarks], bookmarks)
      const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
      const wrapper = ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      )
      const { result } = renderHook(
        () => useBookmark({ entryId: 'e1', bookmarked }),
        { wrapper },
      )
      return { result, queryClient, invalidate }
    }

    const briefingBookmarked = (queryClient: QueryClient) =>
      queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing])?.items[0]
        .bookmarked

    it('bookmarks by id and flips the briefing item at once', async () => {
      createBookmarkMock.mockResolvedValue({} as never)
      const { result, queryClient } = briefingSetup({ bookmarked: false })

      act(() => result.current.toggleBookmark())

      await waitFor(() => expect(briefingBookmarked(queryClient)).toBe(true))
      expect(createBookmarkMock).toHaveBeenCalledWith('e1')
    })

    it('refetches the Bookmarked list instead of appending', async () => {
      createBookmarkMock.mockResolvedValue({} as never)
      const bookmarks = page([])
      const { result, queryClient, invalidate } = briefingSetup({
        bookmarked: false,
        bookmarks,
      })

      act(() => result.current.toggleBookmark())

      await waitFor(() =>
        expect(invalidate).toHaveBeenCalledWith({
          queryKey: [QueryKeys.Bookmarks],
        }),
      )
      expect(queryClient.getQueryData([QueryKeys.Bookmarks])).toEqual(bookmarks)
    })

    it('rolls the briefing item back when the request fails', async () => {
      deleteBookmarkMock.mockRejectedValue(new Error('boom'))
      const { result, queryClient } = briefingSetup({ bookmarked: true })

      act(() => result.current.toggleBookmark())

      await waitFor(() => expect(deleteBookmarkMock).toHaveBeenCalled())
      await waitFor(() => expect(briefingBookmarked(queryClient)).toBe(true))
    })
  })

  describe('when the Briefing is cached alongside the feed', () => {
    // Mounts a Briefing observer configured like useCurrentBriefing (never
    // stale, no focus/reconnect refetch), so a cancelled fetch has nothing
    // to restart it but the bookmark hook itself.
    const briefingObserverSetup = (
      briefingFn: () => Promise<BriefingOut | null>,
    ) => {
      const queryClient = new QueryClient({
        defaultOptions: {
          queries: { retry: false },
          mutations: { retry: false },
        },
      })
      const target = entry('e1', false)
      queryClient.setQueryData([QueryKeys.News, undefined], page([target]))
      queryClient.setQueryData([QueryKeys.Bookmarks], page([]))
      const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
      const wrapper = ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      )
      const { result } = renderHook(
        () => ({
          briefing: useQuery({
            queryKey: [QueryKeys.Briefing],
            queryFn: briefingFn,
            staleTime: Infinity,
            refetchOnWindowFocus: false,
            refetchOnReconnect: false,
          }),
          bookmark: useBookmark({
            entryId: target.id,
            bookmarked: false,
            entry: target,
          }),
        }),
        { wrapper },
      )
      return { result, queryClient, invalidate }
    }

    it('refetches the Briefing when a bookmark cancels its fetch', async () => {
      const briefing = briefingWith('e2', false)
      let resolveFirst: (value: BriefingOut) => void = () => {}
      const briefingFn = vi
        .fn<() => Promise<BriefingOut | null>>()
        .mockImplementationOnce(
          () =>
            new Promise<BriefingOut>((resolve) => {
              resolveFirst = resolve
            }),
        )
        .mockResolvedValue(briefing)
      const { result, queryClient, invalidate } =
        briefingObserverSetup(briefingFn)
      await waitFor(() => expect(result.current.briefing.isFetching).toBe(true))

      act(() => result.current.bookmark.toggleBookmark())

      await waitFor(() => expect(createBookmarkMock).toHaveBeenCalled())
      await waitFor(() => expect(queryClient.isMutating()).toBe(0))
      // The cancelled first fetch resolving late must not count.
      resolveFirst(briefingWith('stale', false))
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: [QueryKeys.Briefing],
      })
      await waitFor(() =>
        expect(result.current.briefing.data).toEqual(briefing),
      )
      expect(briefingFn).toHaveBeenCalledTimes(2)
    })

    it('does not invalidate a settled Briefing that has data', async () => {
      const briefingFn = vi
        .fn<() => Promise<BriefingOut | null>>()
        .mockResolvedValue(briefingWith('e1', false))
      const { result, queryClient, invalidate } =
        briefingObserverSetup(briefingFn)
      await waitFor(() => expect(result.current.briefing.isSuccess).toBe(true))

      act(() => result.current.bookmark.toggleBookmark())

      await waitFor(() => expect(createBookmarkMock).toHaveBeenCalled())
      await waitFor(() => expect(queryClient.isMutating()).toBe(0))
      expect(invalidate).not.toHaveBeenCalledWith({
        queryKey: [QueryKeys.Briefing],
      })
      expect(briefingFn).toHaveBeenCalledTimes(1)
      expect(result.current.briefing.data?.items[0].bookmarked).toBe(true)
    })
  })

  it('also flips a briefing item that shows the same entry', async () => {
    createBookmarkMock.mockResolvedValue({} as never)
    const { result, queryClient } = setup({ bookmarked: false })
    queryClient.setQueryData([QueryKeys.Briefing], briefingWith('e1', false))

    act(() => result.current.toggleBookmark())

    await waitFor(() =>
      expect(
        queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing])?.items[0]
          .bookmarked,
      ).toBe(true),
    )
  })
})
