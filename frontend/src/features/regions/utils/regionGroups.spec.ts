import { describe, expect, it } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'

import {
  LEVEL_EFFECTS,
  groupCountriesByArea,
  listAlliances,
  nextLevel,
} from './regionGroups'

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null = null,
  preference: RegionPreference = 'normal',
): RegionOut => ({ id, name, kind, parent_id, preference })

const catalog = [
  region('r-europe', 'Europe', 'area'),
  region('r-asia', 'Asia Pacific', 'area'),
  region('r-nato', 'NATO', 'alliance', null, 'fewer'),
  region('r-eu', 'EU', 'alliance', null, 'priority'),
  region('r-germany', 'Germany', 'country', 'r-europe'),
  region('r-france', 'France', 'country', 'r-europe', 'fewer'),
  region('r-japan', 'Japan', 'country', 'r-asia'),
]

describe('LEVEL_EFFECTS', () => {
  it('describes each level in plain words', () => {
    expect(LEVEL_EFFECTS).toEqual({
      fewer: 'Fewer stories',
      normal: 'Default',
      priority: 'More stories',
    })
  })
})

describe('nextLevel', () => {
  it('moves to the clicked level', () => {
    expect(nextLevel('normal', 'priority')).toBe('priority')
    expect(nextLevel('fewer', 'priority')).toBe('priority')
  })

  it('goes back to Normal when the current level is clicked again', () => {
    expect(nextLevel('priority', 'priority')).toBe('normal')
    expect(nextLevel('fewer', 'fewer')).toBe('normal')
  })

  it('keeps Normal when Normal is clicked', () => {
    expect(nextLevel('normal', 'normal')).toBe('normal')
  })
})

describe('listAlliances', () => {
  it('returns only alliances, sorted by name', () => {
    expect(listAlliances(catalog).map((r) => r.name)).toEqual(['EU', 'NATO'])
  })
})

describe('groupCountriesByArea', () => {
  it('returns one group per area, sorted by name, with its countries sorted', () => {
    expect(
      groupCountriesByArea(catalog).map(({ area, countries }) => [
        area.name,
        countries.map((c) => c.name),
      ]),
    ).toEqual([
      ['Asia Pacific', ['Japan']],
      ['Europe', ['France', 'Germany']],
    ])
  })

  it("counts each area's countries with a level set", () => {
    expect(
      groupCountriesByArea(catalog).map(({ area, setCount }) => [
        area.name,
        setCount,
      ]),
    ).toEqual([
      ['Asia Pacific', 0],
      ['Europe', 1],
    ])
  })

  it('keeps alliances out of every area, whatever their members', () => {
    const countries = groupCountriesByArea(catalog).flatMap((g) => g.countries)
    expect(countries.map((c) => c.kind)).toEqual([
      'country',
      'country',
      'country',
    ])
  })
})
