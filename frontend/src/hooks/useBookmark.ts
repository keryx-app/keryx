import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'

import { newsApi } from '@/api/news'
import type { NewsEntryOut, PaginatedNewsOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'
import {
  addEntryToBookmarksCache,
  patchBookmarkInNewsCache,
  removeEntryFromBookmarksCache,
} from '@/utils/bookmarkCache'

type UseBookmarkArgs = {
  entry: NewsEntryOut
}

type NewsCache = InfiniteData<PaginatedNewsOut>

// The feed's cache key is [QueryKeys.News, tagId, hidePaywalled]
// (useUserNews), not the bare [QueryKeys.News] -- filters match by prefix, so
// this reaches every variant currently cached, not just whichever filter
// happens to be active right now. The Bookmarked tab's list is
// [QueryKeys.Bookmarks] (useBookmarkedNews).
const NEWS_FILTERS = { queryKey: [QueryKeys.News] }
const BOOKMARKS_FILTERS = { queryKey: [QueryKeys.Bookmarks] }

/**
 * Toggles a news entry's bookmark, updating the feed ([QueryKeys.News]) and
 * the Bookmarked tab ([QueryKeys.Bookmarks]) caches optimistically. Shared
 * so the Briefing (KER-180) can bookmark too; a feature can't import another
 * feature's hooks.
 */
export const useBookmark = ({ entry }: UseBookmarkArgs) => {
  const queryClient = useQueryClient()
  const bookmarked = entry.bookmarked ?? false

  const { mutate } = useMutation({
    mutationFn: async (nextBookmarked: boolean): Promise<void> => {
      if (nextBookmarked) {
        await newsApi.createBookmark(entry.id)
      } else {
        await newsApi.deleteBookmark(entry.id)
      }
    },
    onMutate: async (nextBookmarked: boolean) => {
      await Promise.all([
        queryClient.cancelQueries(NEWS_FILTERS),
        queryClient.cancelQueries(BOOKMARKS_FILTERS),
      ])
      const previous = [
        ...queryClient.getQueriesData<NewsCache>(NEWS_FILTERS),
        ...queryClient.getQueriesData<NewsCache>(BOOKMARKS_FILTERS),
      ]
      queryClient.setQueriesData<NewsCache>(
        NEWS_FILTERS,
        (data) =>
          data && patchBookmarkInNewsCache(data, entry.id, nextBookmarked),
      )
      // KER-124: the Bookmarked tab is patched in place rather than
      // invalidated, so a removed row disappears (and the tab count moves)
      // the moment it's clicked, without waiting on a refetch.
      queryClient.setQueriesData<NewsCache>(
        BOOKMARKS_FILTERS,
        (data) =>
          data &&
          (nextBookmarked
            ? addEntryToBookmarksCache(data, entry)
            : removeEntryFromBookmarksCache(data, entry.id)),
      )
      return { previous }
    },
    onError: (_error, _nextBookmarked, context) => {
      context?.previous.forEach(([queryKey, data]) => {
        queryClient.setQueryData(queryKey, data)
      })
    },
    // Deliberately no unconditional onSettled invalidate: both lists are
    // assumed to match the server after the optimistic patch, and a refetch
    // here is exactly the extra request KER-124 removes. Any drift heals on
    // useBookmarkedNews's next stale refetch. The one exception: if the
    // Bookmarked list has no data at all, onMutate's cancelQueries aborted
    // its first fetch (an early click) and nothing would ever refetch it, so
    // invalidate to load it.
    onSettled: () => {
      if (queryClient.getQueryData([QueryKeys.Bookmarks]) === undefined) {
        void queryClient.invalidateQueries(BOOKMARKS_FILTERS)
      }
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
