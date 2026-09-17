import type { InfiniteData } from '@tanstack/react-query'

import type { PaginatedNewsOut, VoteType } from '@/api/openapi'

/**
 * Returns a copy of the cached infinite-query data with `newsEntryId`'s
 * `vote` set to `vote`, across every page. Pure — the input is not mutated —
 * so it is safe to hand straight to `queryClient.setQueryData`.
 */
export const patchVoteInNewsCache = (
  data: InfiniteData<PaginatedNewsOut>,
  newsEntryId: string,
  vote: VoteType | null,
): InfiniteData<PaginatedNewsOut> => ({
  ...data,
  pages: data.pages.map((page) => ({
    ...page,
    items: page.items.map((item) =>
      item.type !== 'group' && item.id === newsEntryId
        ? { ...item, vote }
        : item,
    ),
  })),
})
