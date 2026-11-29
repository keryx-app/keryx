import { useInfiniteQuery } from '@tanstack/react-query'

import { storiesApi } from '@/api/stories'
import { QueryKeys } from '@/lib/query-keys'

const PAGE_SIZE = 10

/** The reader's saved stories (GET /stories/bookmarks), the most recently
 * active first, a page at a time. `total` counts every saved story, for the
 * Bookmarked tab's badge. `useStoryBookmark` keeps this cache in step when a
 * story is saved or unsaved anywhere. */
export const useSavedStories = () => {
  const {
    data,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useInfiniteQuery({
    queryKey: [QueryKeys.StoryBookmarks],
    queryFn: async ({ pageParam }) => {
      const response = await storiesApi.listStoryBookmarks(PAGE_SIZE, pageParam)
      return response.data
    },
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.reduce(
        (count, page) => count + page.items.length,
        0,
      )
      return loaded < lastPage.pagination.total ? loaded : undefined
    },
    staleTime: 60_000,
  })

  return {
    stories: data?.pages.flatMap((page) => page.items) ?? [],
    total: data?.pages[0]?.pagination.total ?? 0,
    isLoading,
    isFetching: isFetching && !isFetchingNextPage,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  }
}
