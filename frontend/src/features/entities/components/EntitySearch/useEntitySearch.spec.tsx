import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { EntityRuleOut, EntitySearchResultOut } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { entitiesApi } from '@/features/entities/api/entitiesApi'

import { useEntitySearch } from './useEntitySearch'

vi.mock('@/features/entities/api/entitiesApi', () => ({
  entitiesApi: { searchEntities: vi.fn() },
}))

vi.mock('@/api/users', () => ({
  usersApi: { listMyEntities: vi.fn(), updateMyEntity: vi.fn() },
}))

const searchEntitiesMock = vi.mocked(entitiesApi.searchEntities)
const listMyEntitiesMock = vi.mocked(usersApi.listMyEntities)
const updateMyEntityMock = vi.mocked(usersApi.updateMyEntity)

const ada: EntitySearchResultOut = {
  id: 'e-ada',
  name: 'Ada Lovelace',
  article_count: 3,
}
const adam: EntitySearchResultOut = {
  id: 'e-adam',
  name: 'Adam Smith',
  article_count: 1,
}
const adamMuted: EntityRuleOut = {
  entity: { id: 'e-adam', name: 'Adam Smith' },
  rule: 'mute',
  updated_at: '2026-11-24T10:00:00Z',
}

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider
    client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
  >
    {children}
  </QueryClientProvider>
)

describe('useEntitySearch', () => {
  beforeEach(() => {
    searchEntitiesMock.mockReset()
    listMyEntitiesMock.mockReset()
    updateMyEntityMock.mockReset()
    // @ts-expect-error only the fields the hook reads matter here
    searchEntitiesMock.mockResolvedValue({ data: { entities: [ada, adam] } })
    listMyEntitiesMock.mockResolvedValue(
      // @ts-expect-error only the fields the hook reads matter here
      { data: { entities: [adamMuted] } },
    )
    // @ts-expect-error only the promise resolution matters here
    updateMyEntityMock.mockResolvedValue({ data: undefined })
  })

  it('stays closed and does not search below 2 characters', async () => {
    const { result } = renderHook(() => useEntitySearch(), { wrapper })

    act(() => result.current.setQuery(' a '))
    await new Promise((resolve) => setTimeout(resolve, 400))

    expect(result.current.isOpen).toBe(false)
    expect(searchEntitiesMock).not.toHaveBeenCalled()
  })

  it('waits for the reader to pause, then searches the trimmed text once', async () => {
    const { result } = renderHook(() => useEntitySearch(), { wrapper })

    act(() => result.current.setQuery('ad'))
    act(() => result.current.setQuery('ada '))
    expect(result.current.isOpen).toBe(true)
    expect(result.current.isSearching).toBe(true)
    expect(searchEntitiesMock).not.toHaveBeenCalled()

    await waitFor(() => expect(result.current.results).toHaveLength(2))
    expect(searchEntitiesMock).toHaveBeenCalledTimes(1)
    expect(searchEntitiesMock).toHaveBeenCalledWith('ada')
    expect(result.current.isSearching).toBe(false)
  })

  it("labels each result with the reader's current rule", async () => {
    const { result } = renderHook(() => useEntitySearch(), { wrapper })

    act(() => result.current.setQuery('ad'))

    await waitFor(() =>
      expect(result.current.results).toEqual([
        { ...ada, rule: null },
        { ...adam, rule: 'mute' },
      ]),
    )
  })

  it('reports a failed search', async () => {
    searchEntitiesMock.mockRejectedValue(new Error('boom'))
    const { result } = renderHook(() => useEntitySearch(), { wrapper })

    act(() => result.current.setQuery('ad'))

    await waitFor(() => expect(result.current.isError).toBe(true))
  })

  it('follows a picked entity, then clears and closes the field', async () => {
    const { result } = renderHook(() => useEntitySearch(), { wrapper })
    act(() => result.current.setQuery('ad'))
    await waitFor(() => expect(result.current.results).toHaveLength(2))

    act(() => result.current.follow(result.current.results[1]))

    expect(result.current.query).toBe('')
    expect(result.current.isOpen).toBe(false)
    await waitFor(() =>
      expect(updateMyEntityMock).toHaveBeenCalledWith('e-adam', {
        rule: 'follow',
      }),
    )
    expect(result.current.followFailedFor).toBeNull()
  })

  it('names the entity when following it fails', async () => {
    updateMyEntityMock.mockRejectedValue(new Error('boom'))
    const { result } = renderHook(() => useEntitySearch(), { wrapper })
    act(() => result.current.setQuery('ad'))
    await waitFor(() => expect(result.current.results).toHaveLength(2))

    act(() => result.current.follow(result.current.results[0]))

    await waitFor(() =>
      expect(result.current.followFailedFor).toBe('Ada Lovelace'),
    )
  })

  it('closes on close() and reopens when the reader types again', async () => {
    const { result } = renderHook(() => useEntitySearch(), { wrapper })
    act(() => result.current.setQuery('ad'))

    act(() => result.current.close())
    expect(result.current.isOpen).toBe(false)

    act(() => result.current.setQuery('ada'))
    expect(result.current.isOpen).toBe(true)
  })
})
