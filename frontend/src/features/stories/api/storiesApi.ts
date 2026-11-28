import { isAxiosError } from 'axios'

import { storiesApi } from '@/api/stories'
import type { StoryPageOut } from '@/api/openapi'

/** The story, or `null` when it doesn't exist (any more): the API answers
 * that with a 404, which isn't worth treating as an error. */
export const fetchStory = async (
  storyId: string,
): Promise<StoryPageOut | null> => {
  try {
    const response = await storiesApi.getStory(storyId)
    return response.data
  } catch (error) {
    if (isAxiosError(error) && error.response?.status === 404) return null
    throw error
  }
}
