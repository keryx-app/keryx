import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../../api/newsApi'
import { useNewsVoteButtons } from './useNewsVoteButtons'

vi.mock('../../api/newsApi', () => ({
  newsApi: { castVote: vi.fn(), deleteVote: vi.fn() },
}))

const castVoteMock = vi.mocked(newsApi.castVote)
const deleteVoteMock = vi.mocked(newsApi.deleteVote)

type CacheVote = 'upvote' | 'downvote' | null

const newsData = (vote: CacheVote) => ({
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
          vote,
        },
      ],
      pagination: { total: 1, limit: 10, offset: 0 },
    },
  ],
})

const setup = (vote: CacheVote = null) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  queryClient.setQueryData([QueryKeys.News], newsData(vote))
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { result } = renderHook(
    () => useNewsVoteButtons({ newsEntryId: 'e1', vote }),
    { wrapper },
  )
  return { result, queryClient }
}

const cachedVote = (queryClient: QueryClient): CacheVote =>
  (queryClient.getQueryData([QueryKeys.News]) as ReturnType<typeof newsData>)
    .pages[0].items[0].vote

describe('useNewsVoteButtons', () => {
  beforeEach(() => {
    castVoteMock.mockReset()
    deleteVoteMock.mockReset()
    // @ts-expect-error only the promise resolution matters here
    castVoteMock.mockResolvedValue({
      data: { news_entry_id: 'e1', vote_type: 'upvote' },
    })
    // @ts-expect-error only the promise resolution matters here
    deleteVoteMock.mockResolvedValue({ data: undefined })
  })

  it('reflects the current vote', () => {
    const { result } = setup('upvote')

    expect(result.current.isUpvoted).toBe(true)
    expect(result.current.isDownvoted).toBe(false)
  })

  it('optimistically patches the cache and calls the api on upvote', async () => {
    const { result, queryClient } = setup(null)

    act(() => result.current.upvote())

    await waitFor(() => expect(cachedVote(queryClient)).toBe('upvote'))
    expect(castVoteMock).toHaveBeenCalledWith('e1', { vote_type: 'upvote' })
  })

  it('clears the vote when the already-active arrow is clicked', async () => {
    const { result, queryClient } = setup('upvote')

    act(() => result.current.upvote())

    await waitFor(() => expect(cachedVote(queryClient)).toBeNull())
    expect(deleteVoteMock).toHaveBeenCalledWith('e1')
    expect(castVoteMock).not.toHaveBeenCalled()
  })

  it('clears a downvote when the down arrow is clicked again', async () => {
    const { result, queryClient } = setup('downvote')

    act(() => result.current.downvote())

    await waitFor(() => expect(cachedVote(queryClient)).toBeNull())
    expect(deleteVoteMock).toHaveBeenCalledWith('e1')
  })

  it('switches directly from upvote to downvote', async () => {
    const { result, queryClient } = setup('upvote')

    act(() => result.current.downvote())

    await waitFor(() => expect(cachedVote(queryClient)).toBe('downvote'))
    expect(castVoteMock).toHaveBeenCalledWith('e1', { vote_type: 'downvote' })
  })

  it('rolls the cache back to the previous vote when the request fails', async () => {
    castVoteMock.mockRejectedValueOnce(new Error('boom'))
    const { result, queryClient } = setup('downvote')

    act(() => result.current.upvote())

    await waitFor(() =>
      expect(castVoteMock).toHaveBeenCalledWith('e1', { vote_type: 'upvote' }),
    )
    await waitFor(() => expect(cachedVote(queryClient)).toBe('downvote'))
  })
})
