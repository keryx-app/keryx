import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData, QueryClient, QueryKey } from '@tanstack/react-query'

import type { EntityRule, PaginatedNewsOut } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'
import { patchEntityRuleInNewsCache } from '@/utils/entityRuleCache'

// Shared by the settings page (KER-196), search (KER-199) and the feed's
// entity chips (KER-200), so it lives in the shared layer.

type UseEntityRulesQueryOptions = {
  /** Gates the request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
}

type NewsCache = InfiniteData<PaginatedNewsOut>
type ChipListSnapshot = { previous: Array<[QueryKey, NewsCache | undefined]> }

// The lists that show entity chips: the feed, cached per filter under
// [News, tagId, hidePaywalled] (useUserNews), and the Bookmarked tab under
// [Bookmarks] (useBookmarkedNews). Filters match by prefix, so these reach
// every cached variant.
const CHIP_LIST_FILTERS = [
  { queryKey: [QueryKeys.News] },
  { queryKey: [QueryKeys.Bookmarks] },
]

// Changing a rule rebuilds the reader's feed on the server and changes
// their Top stories, so both refetch. The returned promise covers only the rules list: the
// mutation stays pending until the list shows the change, without waiting
// on the heavier feed refetch.
const refreshAfterRuleChange = (queryClient: QueryClient) => {
  queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
  queryClient.invalidateQueries({ queryKey: [QueryKeys.TopStories] })
  return queryClient.invalidateQueries({ queryKey: [QueryKeys.UserEntities] })
}

// Shows the new rule on every chip for the entity straight away, and
// returns what was cached so a failed request can put it back.
const showRuleOnChips = async (
  queryClient: QueryClient,
  entityId: string,
  rule: EntityRule | null,
): Promise<ChipListSnapshot> => {
  await Promise.all(
    CHIP_LIST_FILTERS.map((filters) => queryClient.cancelQueries(filters)),
  )
  const previous = CHIP_LIST_FILTERS.flatMap((filters) =>
    queryClient.getQueriesData<NewsCache>(filters),
  )
  for (const filters of CHIP_LIST_FILTERS) {
    queryClient.setQueriesData<NewsCache>(
      filters,
      (data) => data && patchEntityRuleInNewsCache(data, entityId, rule),
    )
  }
  return { previous }
}

const restoreChips = (
  queryClient: QueryClient,
  snapshot: ChipListSnapshot | undefined,
) => {
  snapshot?.previous.forEach(([queryKey, data]) => {
    queryClient.setQueryData(queryKey, data)
  })
}

// showRuleOnChips's cancelQueries aborts a list's first fetch if it is
// still in flight, leaving it with no data and nothing to refetch it
// (NewsTabs always mounts the Bookmarked list for its count). Reload those.
const reloadUnloadedChipLists = (queryClient: QueryClient) => {
  for (const filters of CHIP_LIST_FILTERS) {
    for (const query of queryClient.getQueryCache().findAll(filters)) {
      if (query.state.data === undefined) {
        void queryClient.invalidateQueries({
          queryKey: query.queryKey,
          exact: true,
        })
      }
    }
  }
}

// A shared scope makes TanStack Query run rule changes one after another, so
// rapid taps on one entity cannot save out of order.
const ENTITY_RULE_SCOPE = { id: 'entity-rules' }

// Every entity rule the reader set, newest first (GET /users/me/entities).
export const useEntityRulesQuery = ({
  enabled = true,
}: UseEntityRulesQueryOptions = {}) =>
  useQuery({
    queryKey: [QueryKeys.UserEntities],
    queryFn: async () => {
      const response = await usersApi.listMyEntities()
      return response.data.entities
    },
    enabled,
  })

// Sets or changes the rule for one entity (PUT /users/me/entities/{id}).
export const useSetEntityRuleMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    scope: ENTITY_RULE_SCOPE,
    mutationFn: async ({
      entityId,
      rule,
    }: {
      entityId: string
      rule: EntityRule
    }) => {
      await usersApi.updateMyEntity(entityId, { rule })
    },
    onMutate: ({ entityId, rule }) =>
      showRuleOnChips(queryClient, entityId, rule),
    onError: (_error, _variables, snapshot) =>
      restoreChips(queryClient, snapshot),
    onSuccess: () => refreshAfterRuleChange(queryClient),
    onSettled: () => reloadUnloadedChipLists(queryClient),
  })
}

// Removes the rule for one entity (DELETE /users/me/entities/{id}).
export const useRemoveEntityRuleMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    scope: ENTITY_RULE_SCOPE,
    mutationFn: async (entityId: string) => {
      await usersApi.deleteMyEntity(entityId)
    },
    onMutate: (entityId) => showRuleOnChips(queryClient, entityId, null),
    onError: (_error, _entityId, snapshot) =>
      restoreChips(queryClient, snapshot),
    onSuccess: () => refreshAfterRuleChange(queryClient),
    onSettled: () => reloadUnloadedChipLists(queryClient),
  })
}
