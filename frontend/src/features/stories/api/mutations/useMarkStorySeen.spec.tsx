import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { storiesApi } from '@/api/stories'
import { QueryKeys } from '@/lib/query-keys'

import { useMarkStorySeen } from './useMarkStorySeen'

vi.mock('@/api/stories', () => ({
  storiesApi: { createStoryBookmarkSeen: vi.fn() },
}))

const seenMock = vi.mocked(storiesApi.createStoryBookmarkSeen)

const setup = (initial: { storyId: string; saved: boolean }) => {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false } },
  })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const hook = renderHook(
    ({ storyId, saved }) => useMarkStorySeen(storyId, saved),
    { wrapper, initialProps: initial },
  )
  return { ...hook, invalidate }
}

describe('useMarkStorySeen', () => {
  beforeEach(() => {
    seenMock.mockReset().mockResolvedValue({} as never)
  })

  it('stamps a saved story once and refreshes the saved list', async () => {
    const { rerender, invalidate } = setup({ storyId: 's1', saved: true })

    await waitFor(() => expect(seenMock).toHaveBeenCalledWith('s1'))
    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: [QueryKeys.StoryBookmarks],
      }),
    )
    // A refetch re-renders with the same story and state.
    rerender({ storyId: 's1', saved: true })
    expect(seenMock).toHaveBeenCalledTimes(1)
  })

  it('leaves an unsaved story alone until the reader saves it', async () => {
    const { rerender } = setup({ storyId: 's1', saved: false })
    expect(seenMock).not.toHaveBeenCalled()

    rerender({ storyId: 's1', saved: true })

    await waitFor(() => expect(seenMock).toHaveBeenCalledOnce())
  })
})
