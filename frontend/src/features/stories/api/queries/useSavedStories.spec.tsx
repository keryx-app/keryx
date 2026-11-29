import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { PaginatedSavedStoriesOut, SavedStoryOut } from '@/api/openapi'
import { storiesApi } from '@/api/stories'

import { useSavedStories } from './useSavedStories'

vi.mock('@/api/stories', () => ({
  storiesApi: { listStoryBookmarks: vi.fn() },
}))

const listMock = vi.mocked(storiesApi.listStoryBookmarks)

const page = (ids: string[], total: number, offset: number) =>
  ({
    data: {
      items: ids.map((id) => ({ id }) as SavedStoryOut),
      pagination: { total, limit: 10, offset },
    } satisfies PaginatedSavedStoriesOut,
  }) as Awaited<ReturnType<typeof storiesApi.listStoryBookmarks>>

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider
    client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
  >
    {children}
  </QueryClientProvider>
)

describe('useSavedStories', () => {
  beforeEach(() => listMock.mockReset())

  it('loads the first page and reports the total', async () => {
    listMock.mockResolvedValue(page(['a', 'b'], 2, 0))

    const { result } = renderHook(() => useSavedStories(), { wrapper })

    await waitFor(() => expect(result.current.stories).toHaveLength(2))
    expect(result.current.total).toBe(2)
    expect(result.current.hasNextPage).toBe(false)
    expect(listMock).toHaveBeenCalledWith(10, 0)
  })

  it('asks for the next page from what is loaded', async () => {
    listMock
      .mockResolvedValueOnce(page(['a'], 2, 0))
      .mockResolvedValueOnce(page(['b'], 2, 1))
    const { result } = renderHook(() => useSavedStories(), { wrapper })
    await waitFor(() => expect(result.current.hasNextPage).toBe(true))

    await act(() => result.current.fetchNextPage())

    await waitFor(() =>
      expect(result.current.stories.map((s) => s.id)).toEqual(['a', 'b']),
    )
    expect(listMock).toHaveBeenLastCalledWith(10, 1)
  })
})
