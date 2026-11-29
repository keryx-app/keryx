import type { EntityRule, EntityRuleOut } from '@/api/openapi'

export type EntityRuleGroup = {
  rule: EntityRule
  title: string
  description: string
  rules: EntityRuleOut[]
}

// The reader-facing name of each rule, shared by the groups and the search
// suggestions.
export const ENTITY_RULE_TITLES = {
  follow: 'Following',
  less: 'Less',
  mute: 'Muted',
} as const satisfies Record<EntityRule, string>

// Mirrors the scoring in docs/architecture/c4.md (Follow +1, Less −0.5,
// Mute removes the story).
const GROUPS: Omit<EntityRuleGroup, 'rules'>[] = [
  {
    rule: 'follow',
    title: ENTITY_RULE_TITLES.follow,
    description:
      'Stories about these rank higher in your feed and Top stories.',
  },
  {
    rule: 'less',
    title: ENTITY_RULE_TITLES.less,
    description: 'Stories about these rank lower.',
  },
  {
    rule: 'mute',
    title: ENTITY_RULE_TITLES.mute,
    description:
      'Stories about these are hidden from your feed and Top stories.',
  },
]

// Splits the reader's rules into Following, Less and Muted, keeping the
// API's newest-first order inside each group and dropping empty groups.
export const groupEntityRules = (rules: EntityRuleOut[]): EntityRuleGroup[] =>
  GROUPS.map((group) => ({
    ...group,
    rules: rules.filter((r) => r.rule === group.rule),
  })).filter((group) => group.rules.length > 0)
