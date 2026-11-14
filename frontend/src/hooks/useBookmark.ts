import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData, QueryKey } from '@tanstack/react-query'

import { newsApi } from '@/api/news'
import type { BriefingOut, NewsEntryOut, PaginatedNewsOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'
import {
  addEntryToBookmarksCache,
  patchBookmarkInBriefing,
  patchBookmarkInNewsCache,
  removeEntryFromBookmarksCache,
} from '@/utils/bookmarkCache'

type UseBookmarkArgs = {
  entryId: string
  bookmarked: boolean
  /** The full entry, when the caller has one (the feed does): a new bookmark
   * is then appended to the Bookmarked list in place. Without it (a
   * briefing item), that list is refetched instead. */
  entry?: NewsEntryOut
}

type NewsCache = InfiniteData<PaginatedNewsOut>

// The feed's cache key is [QueryKeys.News, tagId, hidePaywalled]
// (useUserNews), not the bare [QueryKeys.News] -- filters match by prefix, so
// this reaches every variant currently cached, not just whichever filter
// happens to be active right now. The Bookmarked tab's list is
// [QueryKeys.Bookmarks] (useBookmarkedNews).
const NEWS_FILTERS = { queryKey: [QueryKeys.News] }
const BOOKMARKS_FILTERS = { queryKey: [QueryKeys.Bookmarks] }
const BRIEFING_FILTERS = { queryKey: [QueryKeys.Briefing] }

/**
 * Toggles a news entry's bookmark, updating the feed ([QueryKeys.News]), the
 * Bookmarked tab ([QueryKeys.Bookmarks]) and the Briefing
 * ([QueryKeys.Briefing]) caches optimistically, so the icon flips everywhere
 * the entry shows. Shared because the feed and the Briefing both bookmark.
 */
export const useBookmark = ({
  entryId,
  bookmarked,
  entry,
}: UseBookmarkArgs) => {
  const queryClient = useQueryClient()

  const { mutate } = useMutation({
    mutationFn: async (nextBookmarked: boolean): Promise<void> => {
      if (nextBookmarked) {
        await newsApi.createBookmark(entryId)
      } else {
        await newsApi.deleteBookmark(entryId)
      }
    },
    onMutate: async (nextBookmarked: boolean) => {
      // The Briefing never refetches on its own (staleTime Infinity, no
      // focus/reconnect refetch), so a fetch cancelled here would be lost:
      // remember it to restart it once the bookmark settles.
      const briefingWasFetching = queryClient.isFetching(BRIEFING_FILTERS) > 0
      await Promise.all([
        queryClient.cancelQueries(NEWS_FILTERS),
        queryClient.cancelQueries(BOOKMARKS_FILTERS),
        queryClient.cancelQueries(BRIEFING_FILTERS),
      ])
      const previous: [QueryKey, unknown][] = [
        ...queryClient.getQueriesData(NEWS_FILTERS),
        ...queryClient.getQueriesData(BOOKMARKS_FILTERS),
        ...queryClient.getQueriesData(BRIEFING_FILTERS),
      ]
      queryClient.setQueriesData<NewsCache>(
        NEWS_FILTERS,
        (data) =>
          data && patchBookmarkInNewsCache(data, entryId, nextBookmarked),
      )
      // KER-124: the Bookmarked tab is patched in place rather than
      // invalidated, so a removed row disappears (and the tab count moves)
      // the moment it's clicked, without waiting on a refetch.
      queryClient.setQueriesData<NewsCache>(
        BOOKMARKS_FILTERS,
        (data) =>
          data &&
          (nextBookmarked
            ? entry
              ? addEntryToBookmarksCache(data, entry)
              : data
            : removeEntryFromBookmarksCache(data, entryId)),
      )
      queryClient.setQueriesData<BriefingOut | null>(
        BRIEFING_FILTERS,
        (data) =>
          data && patchBookmarkInBriefing(data, entryId, nextBookmarked),
      )
      return { previous, briefingWasFetching }
    },
    onError: (_error, _nextBookmarked, context) => {
      context?.previous.forEach(([queryKey, data]) => {
        queryClient.setQueryData(queryKey, data)
      })
    },
    // Deliberately no unconditional invalidate (KER-124): the lists are
    // assumed to match the server after the optimistic patch. Two
    // exceptions refetch the Bookmarked list: it has no data at all (an
    // early click aborted its first fetch), or a bookmark was added without
    // a full entry to append (a briefing item). The Briefing is refetched
    // when this mutation cancelled its fetch, or it is cached with no data.
    onSettled: (_data, _error, nextBookmarked, context) => {
      if (
        queryClient.getQueryData([QueryKeys.Bookmarks]) === undefined ||
        (nextBookmarked && entry === undefined)
      ) {
        void queryClient.invalidateQueries(BOOKMARKS_FILTERS)
      }
      const briefing = queryClient.getQueryState([QueryKeys.Briefing])
      if (
        context?.briefingWasFetching ||
        (briefing !== undefined && briefing.data === undefined)
      ) {
        void queryClient.invalidateQueries(BRIEFING_FILTERS)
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
