import { renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { sendStoryExpand } from '@/api/readerEvents'

import { useTrackExpand } from './useTrackExpand'

vi.mock('@/api/readerEvents', () => ({ sendStoryExpand: vi.fn() }))

const sendStoryExpandMock = vi.mocked(sendStoryExpand)

const flush = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('useTrackExpand', () => {
  beforeEach(() => {
    sendStoryExpandMock.mockReset()
    sendStoryExpandMock.mockResolvedValue(undefined)
  })

  it('sends an expand with the story id and source', () => {
    const { result } = renderHook(() => useTrackExpand('top_stories'))

    result.current.trackExpand('story-1')

    expect(sendStoryExpandMock).toHaveBeenCalledTimes(1)
    expect(sendStoryExpandMock).toHaveBeenCalledWith('story-1', 'top_stories')
  })

  it('swallows a failed request', async () => {
    sendStoryExpandMock.mockRejectedValueOnce(new Error('boom'))
    const { result } = renderHook(() => useTrackExpand('top_stories'))

    expect(() => result.current.trackExpand('story-1')).not.toThrow()
    await flush()

    expect(sendStoryExpandMock).toHaveBeenCalledTimes(1)
  })
})
