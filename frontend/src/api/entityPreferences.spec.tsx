import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { InfiniteData, QueryKey } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type {
  EntityRule,
  EntityRuleOut,
  NewsEntryOut,
  PaginatedNewsOut,
} from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

import {
  useEntityRulesQuery,
  useRemoveEntityRuleMutation,
  useSetEntityRuleMutation,
} from './entityPreferences'

vi.mock('@/api/users', () => ({
  usersApi: {
    listMyEntities: vi.fn(),
    updateMyEntity: vi.fn(),
    deleteMyEntity: vi.fn(),
  },
}))

const listMyEntitiesMock = vi.mocked(usersApi.listMyEntities)
const updateMyEntityMock = vi.mocked(usersApi.updateMyEntity)
const deleteMyEntityMock = vi.mocked(usersApi.deleteMyEntity)

const rule: EntityRuleOut = {
  entity: { id: 'e-nato', name: 'NATO' },
  rule: 'follow',
  updated_at: '2026-11-24T10:00:00Z',
}

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { wrapper, queryClient }
}

const feedEntry: NewsEntryOut = {
  id: 'n1',
  title: 'NATO summit',
  url: 'https://example.com/n1',
  date: '2026-11-25T10:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  entities: [{ id: 'e-nato', name: 'NATO', rule: null }],
}

const feedCache = (
  chipRule: EntityRule | null,
): InfiniteData<PaginatedNewsOut> => ({
  pageParams: [0],
  pages: [
    {
      items: [
        {
          ...feedEntry,
          type: 'entry',
          entities: [{ id: 'e-nato', name: 'NATO', rule: chipRule }],
        },
      ],
      pagination: { total: 1, limit: 10, offset: 0 },
    },
  ],
})

// The feed caches under [News, tagId, hidePaywalled] and the Bookmarked tab
// under [Bookmarks]; seeding two feed variants catches a patch that only
// reaches the bare [News] key.
const CHIP_LIST_KEYS: QueryKey[] = [
  [QueryKeys.News, undefined, false],
  [QueryKeys.News, 'tag-1', false],
  [QueryKeys.Bookmarks],
]

const seedChipLists = (
  queryClient: QueryClient,
  chipRule: EntityRule | null,
) => {
  for (const key of CHIP_LIST_KEYS) {
    queryClient.setQueryData(key, feedCache(chipRule))
  }
}

const rulesInChipLists = (queryClient: QueryClient) =>
  CHIP_LIST_KEYS.map((key) => {
    const item =
      queryClient.getQueryData<InfiniteData<PaginatedNewsOut>>(key)?.pages[0]
        .items[0]
    return item?.type === 'entry' ? item.entities?.[0].rule : undefined
  })

describe('entityPreferences', () => {
  beforeEach(() => {
    listMyEntitiesMock.mockReset()
    updateMyEntityMock.mockReset()
    deleteMyEntityMock.mockReset()
    // @ts-expect-error only the fields the hooks read matter here
    listMyEntitiesMock.mockResolvedValue({ data: { entities: [rule] } })
    // @ts-expect-error only the promise resolution matters here
    updateMyEntityMock.mockResolvedValue({ data: rule })
    // @ts-expect-error only the promise resolution matters here
    deleteMyEntityMock.mockResolvedValue({ data: undefined })
  })

  it('lists the reader’s entity rules', async () => {
    const { wrapper } = createWrapper()
    const { result } = renderHook(() => useEntityRulesQuery(), { wrapper })

    await waitFor(() => expect(result.current.data).toEqual([rule]))
  })

  it('does not fetch when disabled', () => {
    const { wrapper } = createWrapper()
    renderHook(() => useEntityRulesQuery({ enabled: false }), { wrapper })

    expect(listMyEntitiesMock).not.toHaveBeenCalled()
  })

  it('sets a rule and refreshes the rules, the feed and Top stories', async () => {
    const { wrapper, queryClient } = createWrapper()
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
    const { result } = renderHook(() => useSetEntityRuleMutation(), {
      wrapper,
    })

    await act(() =>
      result.current.mutateAsync({ entityId: 'e-nato', rule: 'mute' }),
    )

    expect(updateMyEntityMock).toHaveBeenCalledWith('e-nato', { rule: 'mute' })
    for (const key of [
      QueryKeys.UserEntities,
      QueryKeys.News,
      QueryKeys.TopStories,
    ]) {
      expect(invalidate).toHaveBeenCalledWith({ queryKey: [key] })
    }
  })

  it('removes a rule and refreshes the rules, the feed and Top stories', async () => {
    const { wrapper, queryClient } = createWrapper()
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
    const { result } = renderHook(() => useRemoveEntityRuleMutation(), {
      wrapper,
    })

    await act(() => result.current.mutateAsync('e-nato'))

    expect(deleteMyEntityMock).toHaveBeenCalledWith('e-nato')
    for (const key of [
      QueryKeys.UserEntities,
      QueryKeys.News,
      QueryKeys.TopStories,
    ]) {
      expect(invalidate).toHaveBeenCalledWith({ queryKey: [key] })
    }
  })

  it('invalidates nothing when the removal fails', async () => {
    deleteMyEntityMock.mockRejectedValue(new Error('boom'))
    const { wrapper, queryClient } = createWrapper()
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
    const { result } = renderHook(() => useRemoveEntityRuleMutation(), {
      wrapper,
    })

    await act(async () => {
      await expect(result.current.mutateAsync('e-nato')).rejects.toThrow()
    })

    expect(invalidate).not.toHaveBeenCalled()
  })

  it('shows a new rule on every cached chip list before the server answers', async () => {
    let resolveUpdate: () => void = () => {}
    updateMyEntityMock.mockReturnValue(
      new Promise((resolve) => {
        resolveUpdate = () =>
          resolve({ data: rule } as Awaited<
            ReturnType<typeof usersApi.updateMyEntity>
          >)
      }),
    )
    const { wrapper, queryClient } = createWrapper()
    seedChipLists(queryClient, null)
    const { result } = renderHook(() => useSetEntityRuleMutation(), {
      wrapper,
    })

    act(() => result.current.mutate({ entityId: 'e-nato', rule: 'follow' }))

    await waitFor(() =>
      expect(rulesInChipLists(queryClient)).toEqual([
        'follow',
        'follow',
        'follow',
      ]),
    )
    act(() => resolveUpdate())
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
  })

  it('runs rule changes one after another', async () => {
    let resolveFirst: () => void = () => {}
    updateMyEntityMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveFirst = () =>
          resolve({ data: rule } as Awaited<
            ReturnType<typeof usersApi.updateMyEntity>
          >)
      }),
    )
    deleteMyEntityMock.mockResolvedValue({} as never)
    const { wrapper } = createWrapper()
    const { result } = renderHook(
      () => ({
        set: useSetEntityRuleMutation(),
        remove: useRemoveEntityRuleMutation(),
      }),
      { wrapper },
    )

    act(() => result.current.set.mutate({ entityId: 'e-nato', rule: 'mute' }))
    await waitFor(() => expect(updateMyEntityMock).toHaveBeenCalledTimes(1))
    act(() => result.current.remove.mutate('e-nato'))

    // Give the second mutation a chance to start; it must stay queued.
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(deleteMyEntityMock).not.toHaveBeenCalled()

    act(() => resolveFirst())
    await waitFor(() =>
      expect(deleteMyEntityMock).toHaveBeenCalledWith('e-nato'),
    )
  })

  it('rolls every chip list back when saving a rule fails', async () => {
    updateMyEntityMock.mockRejectedValue(new Error('boom'))
    const { wrapper, queryClient } = createWrapper()
    seedChipLists(queryClient, 'less')
    const { result } = renderHook(() => useSetEntityRuleMutation(), {
      wrapper,
    })

    await act(async () => {
      await expect(
        result.current.mutateAsync({ entityId: 'e-nato', rule: 'mute' }),
      ).rejects.toThrow()
    })

    expect(rulesInChipLists(queryClient)).toEqual(['less', 'less', 'less'])
  })

  it('shows a removed rule as no rule before the server answers', async () => {
    let resolveDelete: () => void = () => {}
    deleteMyEntityMock.mockReturnValue(
      new Promise((resolve) => {
        resolveDelete = () =>
          resolve({ data: undefined } as Awaited<
            ReturnType<typeof usersApi.deleteMyEntity>
          >)
      }),
    )
    const { wrapper, queryClient } = createWrapper()
    seedChipLists(queryClient, 'follow')
    const { result } = renderHook(() => useRemoveEntityRuleMutation(), {
      wrapper,
    })

    act(() => result.current.mutate('e-nato'))

    await waitFor(() =>
      expect(rulesInChipLists(queryClient)).toEqual([null, null, null]),
    )
    act(() => resolveDelete())
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
  })

  it('rolls every chip list back when removing a rule fails', async () => {
    deleteMyEntityMock.mockRejectedValue(new Error('boom'))
    const { wrapper, queryClient } = createWrapper()
    seedChipLists(queryClient, 'follow')
    const { result } = renderHook(() => useRemoveEntityRuleMutation(), {
      wrapper,
    })

    await act(async () => {
      await expect(result.current.mutateAsync('e-nato')).rejects.toThrow()
    })

    expect(rulesInChipLists(queryClient)).toEqual([
      'follow',
      'follow',
      'follow',
    ])
  })

  it('reloads a chip list left without data by the cancelled fetch', async () => {
    const { wrapper, queryClient } = createWrapper()
    // A Bookmarked list whose first fetch never finished: in the cache, no data.
    queryClient
      .getQueryCache()
      .build(queryClient, { queryKey: [QueryKeys.Bookmarks] })
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
    const { result } = renderHook(() => useSetEntityRuleMutation(), {
      wrapper,
    })

    await act(() =>
      result.current.mutateAsync({ entityId: 'e-nato', rule: 'follow' }),
    )

    expect(invalidate).toHaveBeenCalledWith({
      queryKey: [QueryKeys.Bookmarks],
      exact: true,
    })
  })
})
