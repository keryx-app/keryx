import type { InfiniteData } from '@tanstack/react-query'

import type {
  PaginatedSavedStoriesOut,
  StoryPageOut,
  TopStoriesOut,
} from '@/api/openapi'

/** A copy of the story page with `bookmarked` set. Pure, like the helpers
 * below, so it can go straight to `queryClient.setQueryData`. */
export const patchStoryPageBookmark = (
  story: StoryPageOut,
  bookmarked: boolean,
): StoryPageOut => ({ ...story, bookmarked })

/** A copy of a Top stories list with `bookmarked` set on `storyId`'s item,
 * if it's in the list. */
export const patchTopStoriesBookmark = (
  topStories: TopStoriesOut,
  storyId: string,
  bookmarked: boolean,
): TopStoriesOut => ({
  ...topStories,
  items: topStories.items.map((item) =>
    item.story_id === storyId ? { ...item, bookmarked } : item,
  ),
})

/** A copy of the saved stories list with `storyId` removed from every page
 * and each page's total one lower. The total drops even when the story
 * isn't in a loaded page, since the server's count drops either way. */
export const removeStoryFromSavedStories = (
  data: InfiniteData<PaginatedSavedStoriesOut>,
  storyId: string,
): InfiniteData<PaginatedSavedStoriesOut> => ({
  ...data,
  pages: data.pages.map((page) => ({
    ...page,
    items: page.items.filter((item) => item.id !== storyId),
    pagination: {
      ...page.pagination,
      total: Math.max(page.pagination.total - 1, 0),
    },
  })),
})

/** A copy of the saved stories list with each page's total one higher, so
 * the count moves at once. The row itself arrives with the refetch: the
 * list is ordered by the story's activity, which only the server knows.
 * Unchanged if the story is already in a loaded page. */
export const countStoryInSavedStories = (
  data: InfiniteData<PaginatedSavedStoriesOut>,
  storyId: string,
): InfiniteData<PaginatedSavedStoriesOut> => {
  if (data.pages.some((page) => page.items.some((i) => i.id === storyId))) {
    return data
  }
  return {
    ...data,
    pages: data.pages.map((page) => ({
      ...page,
      pagination: { ...page.pagination, total: page.pagination.total + 1 },
    })),
  }
}
