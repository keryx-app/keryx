import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { EntityRuleOut } from '@/api/openapi'
import { usersApi } from '@/api/users'

import { useEntityRules } from './useEntityRules'

vi.mock('@/api/users', () => ({
  usersApi: { listMyEntities: vi.fn(), deleteMyEntity: vi.fn() },
}))

const listMyEntitiesMock = vi.mocked(usersApi.listMyEntities)
const deleteMyEntityMock = vi.mocked(usersApi.deleteMyEntity)

const nato: EntityRuleOut = {
  entity: { id: 'e-nato', name: 'NATO' },
  rule: 'follow',
  updated_at: '2026-11-24T10:00:00Z',
}
const fifa: EntityRuleOut = {
  entity: { id: 'e-fifa', name: 'FIFA' },
  rule: 'mute',
  updated_at: '2026-11-23T10:00:00Z',
}

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return Object.assign(wrapper, { queryClient })
}

describe('useEntityRules', () => {
  beforeEach(() => {
    listMyEntitiesMock.mockReset()
    deleteMyEntityMock.mockReset()
    // @ts-expect-error only the fields the hook reads matter here
    listMyEntitiesMock.mockResolvedValue({ data: { entities: [nato, fifa] } })
    // @ts-expect-error only the promise resolution matters here
    deleteMyEntityMock.mockResolvedValue({ data: undefined })
  })

  it('is loading until the rules arrive, then groups them', async () => {
    const { result } = renderHook(() => useEntityRules(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.groups.map((g) => g.title)).toEqual([
      'Following',
      'Muted',
    ])
  })

  it('does not fetch when disabled', () => {
    const { result } = renderHook(() => useEntityRules({ enabled: false }), {
      wrapper: createWrapper(),
    })

    expect(listMyEntitiesMock).not.toHaveBeenCalled()
    expect(result.current.isLoading).toBe(false)
  })

  it('reports a failed load and retries it', async () => {
    listMyEntitiesMock.mockRejectedValueOnce(new Error('boom'))
    const { result } = renderHook(() => useEntityRules(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isError).toBe(true))
    act(() => result.current.retry())

    await waitFor(() => expect(result.current.isError).toBe(false))
    expect(result.current.groups).toHaveLength(2)
  })

  it('keeps the loaded list when a background refetch fails', async () => {
    const wrapper = createWrapper()
    const { result } = renderHook(() => useEntityRules(), { wrapper })
    await waitFor(() => expect(result.current.groups).toHaveLength(2))

    listMyEntitiesMock.mockRejectedValueOnce(new Error('boom'))
    act(() => {
      void wrapper.queryClient.invalidateQueries()
    })
    await waitFor(() =>
      expect(wrapper.queryClient.getQueryCache().getAll()[0].state.status).toBe(
        'error',
      ),
    )

    expect(listMyEntitiesMock).toHaveBeenCalledTimes(2)
    expect(result.current.isError).toBe(false)
    expect(result.current.groups).toHaveLength(2)
  })

  it('removes a rule, marks it as removing, then shows the refetched list', async () => {
    let resolveDelete: () => void = () => {}
    deleteMyEntityMock.mockReturnValue(
      new Promise((resolve) => {
        resolveDelete = () =>
          resolve({ data: undefined } as Awaited<
            ReturnType<typeof usersApi.deleteMyEntity>
          >)
      }),
    )
    const { result } = renderHook(() => useEntityRules(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.groups).toHaveLength(2))

    act(() => result.current.remove('e-nato'))
    await waitFor(() => expect(result.current.removingId).toBe('e-nato'))

    // @ts-expect-error only the fields the hook reads matter here
    listMyEntitiesMock.mockResolvedValue({ data: { entities: [fifa] } })
    act(() => resolveDelete())

    await waitFor(() => expect(result.current.removingId).toBeNull())
    expect(deleteMyEntityMock).toHaveBeenCalledWith('e-nato')
    expect(result.current.groups.map((g) => g.title)).toEqual(['Muted'])
  })

  it('reports a failed removal', async () => {
    deleteMyEntityMock.mockRejectedValue(new Error('boom'))
    const { result } = renderHook(() => useEntityRules(), {
      wrapper: createWrapper(),
    })
    await waitFor(() => expect(result.current.groups).toHaveLength(2))

    act(() => result.current.remove('e-nato'))

    await waitFor(() => expect(result.current.removeFailed).toBe(true))
    expect(result.current.removingId).toBeNull()
  })
})
