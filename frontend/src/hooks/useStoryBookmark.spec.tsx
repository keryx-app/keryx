import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'
import { AxiosError, AxiosHeaders } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type {
  PaginatedSavedStoriesOut,
  StoryPageOut,
  TopStoriesOut,
  TopStoryItemOut,
} from '@/api/openapi'
import { storiesApi } from '@/api/stories'
import { QueryKeys } from '@/lib/query-keys'

import { useStoryBookmark } from './useStoryBookmark'

vi.mock('@/api/stories', () => ({
  storiesApi: { createStoryBookmark: vi.fn(), deleteStoryBookmark: vi.fn() },
}))

const createMock = vi.mocked(storiesApi.createStoryBookmark)
const deleteMock = vi.mocked(storiesApi.deleteStoryBookmark)

const STORY_KEY = [QueryKeys.Story, 's1']
// Two Top stories variants, as useTopStories caches them per period and
// switch, so a hook that only patched one would show here.
const DAY_KEY = [QueryKeys.TopStories, 'day', true]
const WEEK_KEY = [QueryKeys.TopStories, 'week', false]
const SAVED_KEY = [QueryKeys.StoryBookmarks]

const story = (bookmarked: boolean) =>
  ({ id: 's1', title: 'Talks', bookmarked }) as StoryPageOut

const topStories = (bookmarked: boolean): TopStoriesOut =>
  ({
    period: 'day',
    items: [
      { story_id: 's1', bookmarked } as TopStoryItemOut,
      { story_id: 's2', bookmarked: false } as TopStoryItemOut,
    ],
  }) as TopStoriesOut

const savedList = (ids: string[]): InfiniteData<PaginatedSavedStoriesOut> => ({
  pageParams: [0],
  pages: [
    {
      items: ids.map((id) => ({
        id,
        title: id,
        latest_headline: id,
        update_count: 1,
        latest_entry_at: '2026-11-28T09:00:00Z',
        saved_at: '2026-11-28T09:00:00Z',
        has_new_update: false,
      })),
      pagination: { total: ids.length, limit: 20, offset: 0 },
    },
  ],
})

const notFound = () =>
  new AxiosError('Not found', '404', undefined, undefined, {
    status: 404,
    statusText: 'Not Found',
    data: {},
    headers: {},
    config: { headers: new AxiosHeaders() },
  })

const setup = (bookmarked: boolean) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  queryClient.setQueryData(STORY_KEY, story(bookmarked))
  queryClient.setQueryData(DAY_KEY, topStories(bookmarked))
  queryClient.setQueryData(WEEK_KEY, topStories(bookmarked))
  queryClient.setQueryData(
    SAVED_KEY,
    savedList(bookmarked ? ['s1', 's3'] : ['s3']),
  )
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { result } = renderHook(
    () => useStoryBookmark({ storyId: 's1', bookmarked }),
    { wrapper },
  )
  return { queryClient, invalidate, result }
}

const topFlags = (queryClient: QueryClient, key: unknown[]) =>
  queryClient
    .getQueryData<TopStoriesOut>(key)
    ?.items.map((i) => [i.story_id, i.bookmarked])

const savedIds = (queryClient: QueryClient) => {
  const data =
    queryClient.getQueryData<InfiniteData<PaginatedSavedStoriesOut>>(SAVED_KEY)
  return {
    ids: data?.pages.flatMap((p) => p.items.map((i) => i.id)),
    total: data?.pages[0].pagination.total,
  }
}

describe('useStoryBookmark', () => {
  beforeEach(() => {
    createMock.mockReset().mockResolvedValue({} as never)
    deleteMock.mockReset().mockResolvedValue({} as never)
  })

  it('reports the bookmark state it was given', () => {
    expect(setup(true).result.current.isBookmarked).toBe(true)
  })

  it('saves the story and updates every cache at once', async () => {
    const { queryClient, result } = setup(false)

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(createMock).toHaveBeenCalledWith('s1'))
    expect(queryClient.getQueryData<StoryPageOut>(STORY_KEY)?.bookmarked).toBe(
      true,
    )
    expect(topFlags(queryClient, DAY_KEY)).toEqual([
      ['s1', true],
      ['s2', false],
    ])
    expect(topFlags(queryClient, WEEK_KEY)).toEqual([
      ['s1', true],
      ['s2', false],
    ])
    expect(savedIds(queryClient).total).toBe(2)
  })

  it('unsaves the story and drops it from the saved list', async () => {
    const { queryClient, result } = setup(true)

    act(() => result.current.toggleBookmark())

    await waitFor(() => expect(deleteMock).toHaveBeenCalledWith('s1'))
    expect(queryClient.getQueryData<StoryPageOut>(STORY_KEY)?.bookmarked).toBe(
      false,
    )
    expect(savedIds(queryClient)).toEqual({ ids: ['s3'], total: 1 })
  })

  it('refetches Top stories and the saved list once settled', async () => {
    const { invalidate, result } = setup(false)

    act(() => result.current.toggleBookmark())

    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: [QueryKeys.TopStories],
      }),
    )
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: [QueryKeys.StoryBookmarks],
    })
  })

  it('rolls every cache back when the request fails', async () => {
    createMock.mockRejectedValue(new Error('boom'))
    const { queryClient, invalidate, result } = setup(false)

    act(() => result.current.toggleBookmark())

    await waitFor(() =>
      expect(
        queryClient.getQueryData<StoryPageOut>(STORY_KEY)?.bookmarked,
      ).toBe(false),
    )
    await waitFor(() =>
      expect(topFlags(queryClient, DAY_KEY)).toEqual([
        ['s1', false],
        ['s2', false],
      ]),
    )
    expect(savedIds(queryClient)).toEqual({ ids: ['s3'], total: 1 })
    expect(invalidate).not.toHaveBeenCalledWith({ queryKey: STORY_KEY })
  })

  it('refetches the story page when the story is gone', async () => {
    createMock.mockRejectedValue(notFound())
    const { invalidate, result } = setup(false)

    act(() => result.current.toggleBookmark())

    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: STORY_KEY }),
    )
  })
})
