import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsApi } from '@/api/news'
import { storiesApi } from '@/api/stories'

import { sendEntryOpen, sendStoryExpand } from './readerEvents'

vi.mock('@/api/news', () => ({ newsApi: { createEntryOpen: vi.fn() } }))
vi.mock('@/api/stories', () => ({
  storiesApi: { createStoryExpand: vi.fn() },
}))

const createEntryOpenMock = vi.mocked(newsApi.createEntryOpen)
const createStoryExpandMock = vi.mocked(storiesApi.createStoryExpand)

describe('readerEvents', () => {
  beforeEach(() => {
    createEntryOpenMock.mockReset()
    createStoryExpandMock.mockReset()
    // @ts-expect-error only the promise resolution matters here
    createEntryOpenMock.mockResolvedValue({ data: undefined })
    // @ts-expect-error only the promise resolution matters here
    createStoryExpandMock.mockResolvedValue({ data: undefined })
  })

  it('sends an open with its source over a keepalive fetch', async () => {
    await sendEntryOpen('entry-1', 'feed')

    expect(createEntryOpenMock).toHaveBeenCalledWith(
      'entry-1',
      { source: 'feed' },
      { adapter: 'fetch', fetchOptions: { keepalive: true } },
    )
  })

  it('sends an expand with its source', async () => {
    await sendStoryExpand('story-1', 'top_stories')

    expect(createStoryExpandMock).toHaveBeenCalledWith('story-1', {
      source: 'top_stories',
    })
  })

  it('rejects when the request fails, leaving the swallowing to the hooks', async () => {
    createEntryOpenMock.mockRejectedValueOnce(new Error('boom'))

    await expect(sendEntryOpen('entry-1', 'feed')).rejects.toThrow('boom')
  })
})
