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
      // The cache key is [QueryKeys.News, tagId] (useUserNews), not the bare
      // [QueryKeys.News] -- queryKey filters below match by prefix, so this
      // reaches every tagId variant currently cached, not just whichever
      // filter happens to be active right now.
      await queryClient.cancelQueries({ queryKey: [QueryKeys.News] })
      const previous = queryClient.getQueriesData<NewsCache>({
        queryKey: [QueryKeys.News],
      })
      queryClient.setQueriesData<NewsCache>(
        { queryKey: [QueryKeys.News] },
        (data) =>
          data && patchBookmarkInNewsCache(data, newsEntryId, nextBookmarked),
      )
      return { previous }
    },
    onError: (_error, _nextBookmarked, context) => {
      context?.previous.forEach(([queryKey, data]) => {
        queryClient.setQueryData(queryKey, data)
      })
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
