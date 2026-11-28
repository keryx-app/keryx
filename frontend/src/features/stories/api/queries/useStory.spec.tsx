import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeStory } from '../../testFixtures'
import { fetchStory } from '../storiesApi'
import { useStory } from './useStory'

vi.mock('../storiesApi', () => ({ fetchStory: vi.fn() }))

const fetchStoryMock = vi.mocked(fetchStory)

const setup = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return renderHook(() => useStory('story-1'), { wrapper })
}

describe('useStory', () => {
  beforeEach(() => {
    fetchStoryMock.mockReset()
  })

  it('loads the story', async () => {
    fetchStoryMock.mockResolvedValue(makeStory())

    const { result } = setup()

    await waitFor(() => expect(result.current.story?.id).toBe('story-1'))
    expect(result.current.isNotFound).toBe(false)
    expect(fetchStoryMock).toHaveBeenCalledWith('story-1')
  })

  it('reports a missing story as not found, not as an error', async () => {
    fetchStoryMock.mockResolvedValue(null)

    const { result } = setup()

    await waitFor(() => expect(result.current.isNotFound).toBe(true))
    expect(result.current.isError).toBe(false)
    expect(result.current.story).toBeNull()
  })
})
