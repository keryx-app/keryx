import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'

import type { EntityRule } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

// Shared by the settings page (KER-196), search (KER-199) and the feed's
// entity chips (KER-200), so it lives in the shared layer.

type UseEntityRulesQueryOptions = {
  /** Gates the request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
}

// Changing a rule rebuilds the reader's feed and Briefing on the server, so
// both refetch. The returned promise covers only the rules list: the
// mutation stays pending until the list shows the change, without waiting
// on the heavier feed refetch.
const refreshAfterRuleChange = (queryClient: QueryClient) => {
  queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
  queryClient.invalidateQueries({ queryKey: [QueryKeys.Briefing] })
  return queryClient.invalidateQueries({ queryKey: [QueryKeys.UserEntities] })
}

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
    mutationFn: async ({
      entityId,
      rule,
    }: {
      entityId: string
      rule: EntityRule
    }) => {
      await usersApi.updateMyEntity(entityId, { rule })
    },
    onSuccess: () => refreshAfterRuleChange(queryClient),
  })
}

// Removes the rule for one entity (DELETE /users/me/entities/{id}).
export const useRemoveEntityRuleMutation = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (entityId: string) => {
      await usersApi.deleteMyEntity(entityId)
    },
    onSuccess: () => refreshAfterRuleChange(queryClient),
  })
}
