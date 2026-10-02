import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '../api/newsApi'
import { useFeedTags } from './useFeedTags'

vi.mock('../api/newsApi', () => ({
  newsApi: { listFeedTags: vi.fn() },
}))

const listFeedTagsMock = vi.mocked(newsApi.listFeedTags)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const footballTag = {
  id: 't1',
  title: 'Football',
  category: { id: 'c1', name: 'Sports' },
}

describe('useFeedTags', () => {
  beforeEach(() => {
    listFeedTagsMock.mockReset()
  })

  it('returns an empty list and isLoading true while loading', () => {
    listFeedTagsMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useFeedTags(), {
      wrapper: createWrapper(),
    })

    expect(result.current.tags).toEqual([])
    expect(result.current.isLoading).toBe(true)
  })

  it('returns the tags and isLoading false once the request resolves', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    listFeedTagsMock.mockResolvedValueOnce({ data: { tags: [footballTag] } })

    const { result } = renderHook(() => useFeedTags(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.tags).toEqual([footballTag]))
    expect(result.current.isLoading).toBe(false)
  })

  it('returns an empty list and isLoading false when the request fails, instead of throwing', async () => {
    listFeedTagsMock.mockRejectedValueOnce(new Error('failed'))

    const { result } = renderHook(() => useFeedTags(), {
      wrapper: createWrapper(),
    })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.tags).toEqual([])
  })
})
