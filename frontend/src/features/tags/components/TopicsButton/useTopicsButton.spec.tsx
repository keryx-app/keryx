import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '@/features/user/api/usersApi'
import { QueryKeys } from '@/lib/query-keys'

import { tagsApi } from '../../api/tagsApi'
import { useTopicsButton } from './useTopicsButton'

vi.mock('../../api/tagsApi', () => ({
  tagsApi: { listTags: vi.fn() },
}))
vi.mock('@/features/user/api/usersApi', () => ({
  usersApi: { listMyTags: vi.fn(), updateMyTags: vi.fn() },
}))

const listTagsMock = vi.mocked(tagsApi.listTags)
const listMyTagsMock = vi.mocked(usersApi.listMyTags)
const updateMyTagsMock = vi.mocked(usersApi.updateMyTags)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { wrapper, queryClient }
}

describe('useTopicsButton', () => {
  beforeEach(() => {
    listTagsMock.mockReset()
    listMyTagsMock.mockReset()
    updateMyTagsMock.mockReset()
    // @ts-expect-error only the fields the hook reads are relevant here
    listTagsMock.mockResolvedValue({ data: { tags: [] } })
    // @ts-expect-error only the fields the hook reads are relevant here
    listMyTagsMock.mockResolvedValue({ data: { tags: [] } })
    // @ts-expect-error only the fields the hook reads are relevant here
    updateMyTagsMock.mockResolvedValue({ data: { tags: [] } })
  })

  it('invalidates the news query once the save mutation succeeds', async () => {
    const { wrapper, queryClient } = createWrapper()
    queryClient.setQueryData([QueryKeys.News], {
      items: [],
      pagination: { total: 0, limit: 20, offset: 0 },
    })

    const { result } = renderHook(() => useTopicsButton(), { wrapper })

    act(() => {
      result.current.save()
    })

    await waitFor(() =>
      expect(queryClient.getQueryState([QueryKeys.News])?.isInvalidated).toBe(
        true,
      ),
    )
  })

  it('still invalidates the user tags query once the save mutation succeeds', async () => {
    const { wrapper, queryClient } = createWrapper()
    queryClient.setQueryData([QueryKeys.UserTags], { tags: [] })

    const { result } = renderHook(() => useTopicsButton(), { wrapper })

    act(() => {
      result.current.save()
    })

    await waitFor(() =>
      expect(
        queryClient.getQueryState([QueryKeys.UserTags])?.isInvalidated,
      ).toBe(true),
    )
  })
})
