import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { EntityRuleOut } from '@/api/openapi'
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

  it('sets a rule and refreshes the rules, the feed and the Briefing', async () => {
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
      QueryKeys.Briefing,
    ]) {
      expect(invalidate).toHaveBeenCalledWith({ queryKey: [key] })
    }
  })

  it('removes a rule and refreshes the rules, the feed and the Briefing', async () => {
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
      QueryKeys.Briefing,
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
})
