import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'

import type { PaginatedNewsOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../../api/newsApi'
import { patchBookmarkInNewsCache } from './utils'

type UseBookmarkButtonArgs = {
  newsEntryId: string
  bookmarked: boolean
}

type NewsCache = InfiniteData<PaginatedNewsOut>

export const useBookmarkButton = ({
  newsEntryId,
  bookmarked,
}: UseBookmarkButtonArgs) => {
  const queryClient = useQueryClient()

  const { mutate } = useMutation({
    mutationFn: async (nextBookmarked: boolean): Promise<void> => {
      if (nextBookmarked) {
        await newsApi.createBookmark(newsEntryId)
      } else {
        await newsApi.deleteBookmark(newsEntryId)
      }
    },
    onMutate: async (nextBookmarked: boolean) => {
      await queryClient.cancelQueries({ queryKey: [QueryKeys.News] })
      const previous = queryClient.getQueryData<NewsCache>([QueryKeys.News])
      if (previous) {
        queryClient.setQueryData<NewsCache>(
          [QueryKeys.News],
          patchBookmarkInNewsCache(previous, newsEntryId, nextBookmarked),
        )
      }
      return { previous }
    },
    onError: (_error, _nextBookmarked, context) => {
      if (context?.previous) {
        queryClient.setQueryData([QueryKeys.News], context.previous)
      }
    },
    // The `news` cache is patched optimistically above, but the separate
    // `bookmarks` list (and its tab count) isn't -- inserting/removing a
    // full entry and re-deriving pagination there is significantly more
    // work than it's worth, so it's just invalidated and left to refetch.
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: [QueryKeys.Bookmarks] })
    },
  })

  const toggleBookmark = () => {
    mutate(!bookmarked)
  }

  return {
    isBookmarked: bookmarked,
    toggleBookmark,
  }
}
