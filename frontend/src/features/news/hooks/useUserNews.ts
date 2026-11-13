import { useInfiniteQuery } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'

import { newsApi } from '@/api/news'
import { useFeedTags } from '@/hooks/useFeedTags'
import { QueryKeys } from '@/lib/query-keys'
import { findTagBySlug } from '@/utils/tagSlug'

const PAGE_SIZE = 10

export const useUserNews = () => {
  const { tag, hidePaywalled } = useSearch({ from: '/news' })
  const { tags } = useFeedTags()
  // The URL carries a human-readable slug (e.g. "health-and-medicine"), not
  // the real tag id the backend's `tag_id` filter expects, so it's resolved
  // against the feed-tags list here. While that list is still loading, or
  // if the slug matches nothing in it (a stale/unknown link), falling back
  // to the raw slug string itself means the backend's equality filter can
  // never match a real tag id and naturally returns zero results -- the
  // same "pass straight through, let the backend return empty" behavior
  // relied on for an unresolvable tag_id, rather than silently showing the
  // unfiltered feed while unresolved.
  const tagId = tag ? (findTagBySlug(tags, tag)?.id ?? tag) : undefined

  const {
    data,
    isLoading,
    isFetching,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  } = useInfiniteQuery({
    queryKey: [QueryKeys.News, tagId, hidePaywalled],
    queryFn: async ({ pageParam }) => {
      const response = await newsApi.listNews(
        tagId,
        hidePaywalled,
        PAGE_SIZE,
        pageParam,
      )
      return response.data
    },
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.reduce(
        (total, page) => total + page.items.length,
        0,
      )
      return loaded < lastPage.pagination.total ? loaded : undefined
    },
    // Refetch when the tab regains focus so news stays current for a user
    // coming back after a while. NewsList keeps the existing list on screen
    // and shows a small "Refreshing news…" row above it while this runs
    // (KER-159), so there is no full loading-screen flash. staleTime
    // throttles it to at most once a minute. Remounting on navigation and the
    // connection coming back are still suppressed: those would refetch with
    // nothing useful to show for it. queryClient.invalidateQueries still
    // forces a refetch of active observers regardless of staleTime, so the
    // topic-save refresh path is unaffected.
    staleTime: 60_000,
    refetchOnWindowFocus: true,
    refetchOnReconnect: false,
  })

  return {
    news: data?.pages.flatMap((page) => page.items) ?? [],
    isLoading,
    // isFetching is also true while a next page is loading; callers that want
    // "a full-list refetch is in flight" (e.g. after a topic change) should
    // not see next-page fetches, so isFetchingNextPage is excluded here and
    // exposed separately for the bottom-of-list spinner instead.
    isFetching: isFetching && !isFetchingNextPage,
    isFetchingNextPage,
    isError,
    hasNextPage,
    fetchNextPage,
  }
}
