import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../../api/newsApi'
import { useBookmarkButton } from './useBookmarkButton'

vi.mock('../../api/newsApi', () => ({
  newsApi: { createBookmark: vi.fn(), deleteBookmark: vi.fn() },
}))

const createBookmarkMock = vi.mocked(newsApi.createBookmark)
const deleteBookmarkMock = vi.mocked(newsApi.deleteBookmark)

const newsData = (bookmarked: boolean) => ({
  pageParams: [0],
  pages: [
    {
      items: [
        {
          id: 'e1',
          title: 'Story',
          url: 'https://example.com/e1',
          date: '2026-08-01T00:00:00Z',
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
          bookmarked,
        },
      ],
      pagination: { total: 1, limit: 10, offset: 0 },
    },
  ],
})

// useUserNews caches under [QueryKeys.News, tagId], never the bare
// [QueryKeys.News] -- seeding both the "All" (tagId undefined) and a
// filtered variant here catches a hook that only patches the bare key and
// silently no-ops against the real cache (see useBookmarkButton.ts).
const setup = (bookmarked: boolean) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  queryClient.setQueryData([QueryKeys.News, undefined], newsData(bookmarked))
  queryClient.setQueryData([QueryKeys.News, 'tag-1'], newsData(bookmarked))
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { result } = renderHook(
    () => useBookmarkButton({ newsEntryId: 'e1', bookmarked }),
    { wrapper },
  )
  return { result, queryClient }
}

const cachedBookmarked = (
  queryClient: QueryClient,
  tagId: string | undefined = undefined,
): boolean =>
  (
    queryClient.getQueryData([QueryKeys.News, tagId]) as ReturnType<
      typeof newsData
    >
  ).pages[0].items[0].bookmarked

describe('useBookmarkButton', () => {
  beforeEach(() => {
    createBookmarkMock.mockReset()
    deleteBookmarkMock.mockReset()
    // @ts-expect-error only the promise resolution matters here
    createBookmarkMock.mockResolvedValue({ data: { news_entry_id: 'e1' } })
    // @ts-expect-error only the promise resolution matters here
    deleteBookmarkMock.mockResolvedValue({ data: undefined })
  })

  it('reflects the current bookmarked state', () => {
    const { result } = setup(true)

    expect(result.current.isBookmarked).toBe(true)
  })

  it('optimistically patches the cache and calls createBookmark when toggled on', async () => {
    const { result, queryClient } = setup(false)

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(cachedBookmarked(queryClient)).toBe(true))
    // Also patched under the filtered tagId variant -- a button doesn't
    // know which filter is currently active, so every cached News entry
    // needs to stay consistent regardless.
    expect(cachedBookmarked(queryClient, 'tag-1')).toBe(true)
    expect(createBookmarkMock).toHaveBeenCalledWith('e1')
    expect(deleteBookmarkMock).not.toHaveBeenCalled()
  })

  it('optimistically patches the cache and calls deleteBookmark when toggled off', async () => {
    const { result, queryClient } = setup(true)

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(cachedBookmarked(queryClient)).toBe(false))
    expect(cachedBookmarked(queryClient, 'tag-1')).toBe(false)
    expect(deleteBookmarkMock).toHaveBeenCalledWith('e1')
    expect(createBookmarkMock).not.toHaveBeenCalled()
  })

  it('rolls the cache back when the request fails', async () => {
    createBookmarkMock.mockRejectedValueOnce(new Error('boom'))
    const { result, queryClient } = setup(false)

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(createBookmarkMock).toHaveBeenCalled())
    await waitFor(() => expect(cachedBookmarked(queryClient)).toBe(false))
  })

  it('invalidates the bookmarks query once the mutation settles', async () => {
    const { result, queryClient } = setup(false)
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')

    act(() => result.current.toggleBookmark())

    await waitFor(() =>
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: [QueryKeys.Bookmarks],
      }),
    )
  })
})
