import type { InfiniteData } from '@tanstack/react-query'

import type { PaginatedNewsOut } from '@/api/openapi'

/**
 * Returns a copy of the cached infinite-query data with `newsEntryId`'s
 * `bookmarked` set to `bookmarked`, across every page -- including entries
 * nested inside a group's `entries` (unlike votes, a bookmarked entry can
 * be a group member and still needs its own icon to update instantly).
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
