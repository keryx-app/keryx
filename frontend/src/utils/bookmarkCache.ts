import type { InfiniteData } from '@tanstack/react-query'

import type { BriefingOut, NewsEntryOut, PaginatedNewsOut } from '@/api/openapi'

/**
 * Returns a copy of the cached infinite-query data with `newsEntryId`'s
 * `bookmarked` set to `bookmarked`, across every page -- including entries
 * nested inside a group's `entries` (a bookmarked entry can be a group
 * member and still needs its own icon to update instantly).
 * Pure — the input is not mutated — so it is safe to hand straight to
 * `queryClient.setQueryData`.
 */
export const patchBookmarkInNewsCache = (
  data: InfiniteData<PaginatedNewsOut>,
  newsEntryId: string,
  bookmarked: boolean,
): InfiniteData<PaginatedNewsOut> => ({
  ...data,
  pages: data.pages.map((page) => ({
    ...page,
    items: page.items.map((item) => {
      if (item.type === 'group') {
        return {
          ...item,
          entries: item.entries.map((entry) =>
            entry.id === newsEntryId ? { ...entry, bookmarked } : entry,
          ),
        }
      }
      return item.id === newsEntryId ? { ...item, bookmarked } : item
    }),
  })),
})

/**
 * Returns a copy of the Bookmarked tab's cached infinite-query data with
 * `newsEntryId` filtered out of every page and each page's
 * `pagination.total` one lower. The total drops even when the entry isn't
 * in a loaded page (unbookmarked from Recent news before the tab scrolled
 * that far), since the server's count drops either way -- and both the tab
 * badge and `getNextPageParam` read it. Pure, like the patch above.
 */
export const removeEntryFromBookmarksCache = (
  data: InfiniteData<PaginatedNewsOut>,
  newsEntryId: string,
): InfiniteData<PaginatedNewsOut> => ({
  ...data,
  pages: data.pages.map((page) => ({
    ...page,
    items: page.items.filter((item) => item.id !== newsEntryId),
    pagination: {
      ...page.pagination,
      total: Math.max(page.pagination.total - 1, 0),
    },
  })),
})

/**
 * Returns a copy of the Bookmarked tab's cached infinite-query data with
 * each page's `pagination.total` one higher and, when every bookmark is
 * already loaded, `entry` appended to the last page. The tab lists oldest
 * bookmark first (KER-126), so a new one belongs at the very end; while
 * later pages are still unloaded, the higher total alone makes
 * `getNextPageParam` report another page, and infinite scroll fetches the
 * entry in its real position. If the entry id is already in any loaded page
 * (a stale feed cache, e.g. bookmarked in another tab), `data` is returned
 * unchanged: no append and no total change. Pure, like the patch above.
 */
export const addEntryToBookmarksCache = (
  data: InfiniteData<PaginatedNewsOut>,
  entry: NewsEntryOut,
): InfiniteData<PaginatedNewsOut> => {
  if (data.pages.some((page) => page.items.some((i) => i.id === entry.id))) {
    return data
  }
  const lastIndex = data.pages.length - 1
  const loaded = data.pages.reduce(
    (count, page) => count + page.items.length,
    0,
  )
  const isFullyLoaded =
    lastIndex >= 0 && loaded >= data.pages[lastIndex].pagination.total

  return {
    ...data,
    pages: data.pages.map((page, index) => ({
      ...page,
      items:
        isFullyLoaded && index === lastIndex
          ? [
              ...page.items,
              { ...entry, type: 'entry' as const, bookmarked: true },
            ]
          : page.items,
      pagination: { ...page.pagination, total: page.pagination.total + 1 },
    })),
  }
}

/**
 * Returns a copy of the cached briefing with `bookmarked` set on every item
 * whose representative entry is `entryId` -- the entry a briefing item's
 * bookmark button toggles. Pure, like the helpers above.
 */
export const patchBookmarkInBriefing = (
  data: BriefingOut,
  entryId: string,
  bookmarked: boolean,
): BriefingOut => ({
  ...data,
  items: data.items.map((item) =>
    item.representative_entry_id === entryId ? { ...item, bookmarked } : item,
  ),
})
