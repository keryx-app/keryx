import { AxiosError, AxiosHeaders } from 'axios'
import type { AxiosResponse } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { storiesApi } from '@/api/stories'
import type { StoryPageOut } from '@/api/openapi'

import { makeStory } from '../testFixtures'
import { fetchStory } from './storiesApi'

vi.mock('@/api/stories', () => ({ storiesApi: { getStory: vi.fn() } }))

const getStoryMock = vi.mocked(storiesApi.getStory)

const httpError = (status: number) =>
  new AxiosError('Request failed', 'ERR_BAD_REQUEST', undefined, undefined, {
    status,
    statusText: '',
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: {},
  } as AxiosResponse)

describe('fetchStory', () => {
  beforeEach(() => {
    getStoryMock.mockReset()
  })

  it('returns the story', async () => {
    getStoryMock.mockResolvedValue({
      data: makeStory(),
    } as AxiosResponse<StoryPageOut>)

    expect((await fetchStory('story-1'))?.id).toBe('story-1')
    expect(getStoryMock).toHaveBeenCalledWith('story-1')
  })

  it('returns null for a story that does not exist', async () => {
    getStoryMock.mockRejectedValue(httpError(404))

    expect(await fetchStory('gone')).toBeNull()
  })

  it('rethrows any other failure', async () => {
    getStoryMock.mockRejectedValue(httpError(500))

    await expect(fetchStory('story-1')).rejects.toThrow('Request failed')
  })
})
