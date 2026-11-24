import {
  useEntityRulesQuery,
  useRemoveEntityRuleMutation,
} from '@/api/entityPreferences'
import { groupEntityRules } from '@/features/entities/utils/entityRuleGroups'

type UseEntityRulesOptions = {
  /** Gates the request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
}

// The Entities settings tab: the reader's rules grouped for display, and
// removing one. Removal applies straight away (no Save), and the shared
// mutation refetches the list, the feed and the Briefing.
export const useEntityRules = ({
  enabled = true,
}: UseEntityRulesOptions = {}) => {
  const query = useEntityRulesQuery({ enabled })
  const removal = useRemoveEntityRuleMutation()

  return {
    groups: groupEntityRules(query.data ?? []),
    isLoading: query.isLoading,
    // Only an error with nothing to show; a failed background refetch keeps
    // the loaded list on screen.
    isError: query.isError && query.data === undefined,
    retry: () => {
      void query.refetch()
    },
    remove: (entityId: string) => removal.mutate(entityId),
    removingId: removal.isPending ? removal.variables : null,
    removeFailed: removal.isError,
  }
}
