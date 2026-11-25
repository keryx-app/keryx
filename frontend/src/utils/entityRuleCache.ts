import type { InfiniteData } from '@tanstack/react-query'

import type {
  EntityRule,
  NewsEntryEntityOut,
  PaginatedNewsOut,
} from '@/api/openapi'

type WithEntities = { entities?: Array<NewsEntryEntityOut> }

// Returns the entry itself when it doesn't carry the entity, so untouched
// rows keep their identity and don't re-render.
const patchEntry = <T extends WithEntities>(
  entry: T,
  entityId: string,
  rule: EntityRule | null,
): T => {
  const { entities } = entry
  if (!entities || !entities.some((entity) => entity.id === entityId)) {
    return entry
  }
  return {
    ...entry,
    entities: entities.map((entity) =>
      entity.id === entityId ? { ...entity, rule } : entity,
    ),
  }
}

/**
 * Returns a copy of cached feed (or Bookmarked tab) data with `entityId`'s
 * rule set to `rule` on every entry that carries it, including entries
 * nested in a group. The same entity appears on many entries, and every
 * chip for it should change at once. Pure, so it is safe to hand straight
 * to `queryClient.setQueriesData`.
 */
export const patchEntityRuleInNewsCache = (
  data: InfiniteData<PaginatedNewsOut>,
  entityId: string,
  rule: EntityRule | null,
): InfiniteData<PaginatedNewsOut> => ({
  ...data,
  pages: data.pages.map((page) => ({
    ...page,
    items: page.items.map((item) =>
      item.type === 'group'
        ? {
            ...item,
            entries: item.entries.map((entry) =>
              patchEntry(entry, entityId, rule),
            ),
          }
        : patchEntry(item, entityId, rule),
    ),
  })),
})
