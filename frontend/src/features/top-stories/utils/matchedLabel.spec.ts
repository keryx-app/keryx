import { describe, expect, it } from 'vitest'

import { matchedLabel } from './matchedLabel'

const matched = (
  tags: string[] = [],
  regions: string[] = [],
  entities: string[] = [],
) => ({ tags, regions, entities })

describe('matchedLabel', () => {
  it('labels a priority tag', () => {
    expect(matchedLabel(matched(['Motorsport']))).toBe('Motorsport (Priority)')
  })

  it('joins tags, regions and entities in that order', () => {
    expect(matchedLabel(matched(['Motorsport'], ['Greece'], ['Ferrari']))).toBe(
      'Motorsport (Priority), Greece (a region you follow), you follow Ferrari',
    )
  })

  it('is null when nothing matched', () => {
    expect(matchedLabel(matched())).toBeNull()
  })
})
