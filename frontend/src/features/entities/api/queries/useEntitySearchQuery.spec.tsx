import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { EntitySearchResultOut } from '@/api/openapi'
import { entitiesApi } from '@/features/entities/api/entitiesApi'

import { useEntitySearchQuery } from './useEntitySearchQuery'

vi.mock('@/features/entities/api/entitiesApi', () => ({
  entitiesApi: { searchEntities: vi.fn() },
}))

const searchEntitiesMock = vi.mocked(entitiesApi.searchEntities)

const ada: EntitySearchResultOut = {
  id: 'e-ada',
  name: 'Ada Lovelace',
  article_count: 3,
}

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider
    client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
  >
    {children}
  </QueryClientProvider>
)

describe('useEntitySearchQuery', () => {
  beforeEach(() => {
    searchEntitiesMock.mockReset()
    // @ts-expect-error only the fields the hook reads matter here
    searchEntitiesMock.mockResolvedValue({ data: { entities: [ada] } })
  })

  it('searches by q and returns the entities', async () => {
    const { result } = renderHook(
      () => useEntitySearchQuery({ q: 'ada', enabled: true }),
      { wrapper },
    )

    await waitFor(() => expect(result.current.data).toEqual([ada]))
    expect(searchEntitiesMock).toHaveBeenCalledWith('ada')
  })

  it('does not search when disabled', () => {
    renderHook(() => useEntitySearchQuery({ q: 'a', enabled: false }), {
      wrapper,
    })

    expect(searchEntitiesMock).not.toHaveBeenCalled()
  })
})
