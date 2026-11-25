import { describe, expect, it } from 'vitest'

import type { EntityRule, EntityRuleOut } from '@/api/openapi'

import { ENTITY_RULE_TITLES, groupEntityRules } from './entityRuleGroups'

const rule = (id: string, name: string, r: EntityRule): EntityRuleOut => ({
  entity: { id, name },
  rule: r,
  updated_at: '2026-11-24T10:00:00Z',
})

describe('groupEntityRules', () => {
  it('groups rules as Following, Less and Muted, in that order', () => {
    const groups = groupEntityRules([
      rule('e1', 'NATO', 'mute'),
      rule('e2', 'OpenAI', 'follow'),
      rule('e3', 'FIFA', 'less'),
    ])

    expect(groups.map((g) => g.title)).toEqual(['Following', 'Less', 'Muted'])
    expect(groups.map((g) => g.rules.map((r) => r.entity.name))).toEqual([
      ['OpenAI'],
      ['FIFA'],
      ['NATO'],
    ])
  })

  it('keeps the API order (newest first) inside a group', () => {
    const groups = groupEntityRules([
      rule('e1', 'Newest', 'follow'),
      rule('e2', 'Oldest', 'follow'),
    ])

    expect(groups[0].rules.map((r) => r.entity.name)).toEqual([
      'Newest',
      'Oldest',
    ])
  })

  it('drops groups with no rules', () => {
    const groups = groupEntityRules([rule('e1', 'NATO', 'mute')])

    expect(groups.map((g) => g.rule)).toEqual(['mute'])
  })

  it('returns no groups for no rules', () => {
    expect(groupEntityRules([])).toEqual([])
  })
})

describe('ENTITY_RULE_TITLES', () => {
  it('matches the group titles', () => {
    expect(ENTITY_RULE_TITLES).toEqual({
      follow: 'Following',
      less: 'Less',
      mute: 'Muted',
    })
  })
})
