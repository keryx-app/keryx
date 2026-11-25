import {
  useRemoveEntityRuleMutation,
  useSetEntityRuleMutation,
} from '@/api/entityPreferences'
import type { EntityRule, NewsEntryEntityOut } from '@/api/openapi'

type UseEntityChipArgs = {
  entity: NewsEntryEntityOut
}

// One chip's menu: choose Follow, Less or Mute, or remove the rule. The
// shared mutations update every chip for this entity optimistically, roll
// back on error and refresh the feed and the rules list on success.
export const useEntityChip = ({ entity }: UseEntityChipArgs) => {
  const setRule = useSetEntityRuleMutation()
  const removal = useRemoveEntityRuleMutation()

  const choose = (rule: EntityRule) => {
    if (rule === entity.rule) return
    setRule.mutate({ entityId: entity.id, rule })
  }

  return {
    rule: entity.rule,
    choose,
    removeRule: () => removal.mutate(entity.id),
  }
}
