import { describe, expect, it } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'

import {
  describeReach,
  describeSource,
  groupHasExplicit,
  groupRegionsForTree,
  nextAction,
  resolveInherited,
} from './regionHierarchy'
import type { InheritedLevel } from '@/features/regions/types'

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null = null,
): RegionOut => ({
  id,
  name,
  kind,
  parent_id,
  preference: 'normal',
  explicit: false,
})

const europe = region('r-europe', 'Europe', 'broad_region')
const asia = region('r-asia', 'Asia Pacific', 'broad_region')
const eu = region('r-eu', 'EU', 'bloc', europe.id)
const nordics = region('r-nordics', 'Nordics', 'bloc', europe.id)
const france = region('r-france', 'France', 'country', eu.id)
const germany = region('r-germany', 'Germany', 'country', eu.id)
const norway = region('r-norway', 'Norway', 'country', europe.id)
const japan = region('r-japan', 'Japan', 'country', asia.id)
const catalog = [japan, norway, germany, france, nordics, eu, asia, europe]
const byId = new Map(catalog.map((r) => [r.id, r]))

const fromEurope = (level: RegionPreference): InheritedLevel => ({
  level,
  fromId: europe.id,
  fromName: 'Europe',
})

describe('resolveInherited', () => {
  it('returns null when no ancestor has an explicit setting', () => {
    expect(resolveInherited(france, byId, new Map())).toBeNull()
  })

  it('walks past an unset bloc to a set broad region', () => {
    expect(
      resolveInherited(france, byId, new Map([[europe.id, 'priority']])),
    ).toEqual(fromEurope('priority'))
  })

  it('stops at the nearest explicit ancestor, even an explicit normal', () => {
    expect(
      resolveInherited(
        france,
        byId,
        new Map<string, RegionPreference>([
          [europe.id, 'priority'],
          [eu.id, 'normal'],
        ]),
      ),
    ).toEqual({ level: 'normal', fromId: eu.id, fromName: 'EU' })
  })

  it("ignores the region's own explicit setting", () => {
    expect(
      resolveInherited(france, byId, new Map([[france.id, 'fewer']])),
    ).toBeNull()
  })
})

describe('nextAction', () => {
  it('sets a level the region does not have explicitly', () => {
    expect(
      nextAction({ explicit: false, preference: 'normal' }, 'priority'),
    ).toEqual({ type: 'set', level: 'priority' })
  })

  it('replaces an explicit level with a different one', () => {
    expect(
      nextAction({ explicit: true, preference: 'fewer' }, 'priority'),
    ).toEqual({ type: 'set', level: 'priority' })
  })

  it('clears the setting when its explicit level is clicked again', () => {
    expect(
      nextAction({ explicit: true, preference: 'fewer' }, 'fewer'),
    ).toEqual({ type: 'reset' })
  })
})

describe('describeSource', () => {
  it('says "Not set" when nothing is set anywhere up the chain', () => {
    expect(
      describeSource({
        explicit: false,
        preference: 'normal',
        inherited: null,
      }),
    ).toEqual({ text: 'Not set', tone: 'muted' })
  })

  it('names the ancestor an inherited level comes from', () => {
    expect(
      describeSource({
        explicit: false,
        preference: 'normal',
        inherited: fromEurope('priority'),
      }),
    ).toEqual({ text: 'Inherited from Europe', tone: 'muted' })
  })

  it('says "Set here" for an explicit level with no set ancestor', () => {
    expect(
      describeSource({ explicit: true, preference: 'fewer', inherited: null }),
    ).toEqual({ text: 'Set here', tone: 'set' })
  })

  it('notes when an explicit level matches the inherited one', () => {
    expect(
      describeSource({
        explicit: true,
        preference: 'priority',
        inherited: fromEurope('priority'),
      }),
    ).toEqual({ text: 'Set here, same as Europe', tone: 'set' })
  })

  it('flags an explicit level that differs from the inherited one as an override', () => {
    expect(
      describeSource({
        explicit: true,
        preference: 'normal',
        inherited: fromEurope('priority'),
      }),
    ).toEqual({ text: 'Overrides Europe', tone: 'override' })
  })
})

describe('describeReach', () => {
  const resolved = (
    r: RegionOut,
    explicitLevel?: RegionPreference,
    inherited: InheritedLevel | null = null,
  ) => ({
    ...r,
    explicit: explicitLevel !== undefined,
    preference: explicitLevel ?? ('normal' as const),
    inherited,
  })
  const setEurope = resolved(europe, 'priority')
  const regions = [
    setEurope,
    resolved(eu, undefined, fromEurope('priority')),
    resolved(nordics, undefined, fromEurope('priority')),
    resolved(france, undefined, fromEurope('priority')),
    resolved(germany, 'normal', fromEurope('priority')),
    resolved(norway, undefined, fromEurope('priority')),
  ]

  it("counts the countries that take a set broad region's level, skipping ones set more specifically", () => {
    expect(describeReach(setEurope, regions)).toEqual({ applied: 2, total: 3 })
  })

  it('returns null for a region with no explicit setting', () => {
    expect(describeReach(regions[1], regions)).toBeNull()
  })

  it('returns null for a country', () => {
    expect(describeReach(regions[4], regions)).toBeNull()
  })

  it('returns null for a set bloc with no countries', () => {
    const setNordics = resolved(nordics, 'fewer', fromEurope('priority'))
    expect(describeReach(setNordics, [...regions, setNordics])).toBeNull()
  })
})

describe('groupRegionsForTree', () => {
  it('makes one group per broad region, sorted by name', () => {
    expect(groupRegionsForTree(catalog).map((g) => g.broadRegion.name)).toEqual(
      ['Asia Pacific', 'Europe'],
    )
  })

  it('nests countries under their bloc and lists bloc-less countries separately', () => {
    const europeGroup = groupRegionsForTree(catalog)[1]

    expect(
      europeGroup.blocs.map(({ bloc, members }) => [
        bloc.name,
        members.map((m) => m.name),
      ]),
    ).toEqual([
      ['EU', ['France', 'Germany']],
      ['Nordics', []],
    ])
    expect(europeGroup.unaffiliated.map((r) => r.name)).toEqual(['Norway'])
    expect(europeGroup.countryCount).toBe(3)
  })
})

describe('groupHasExplicit', () => {
  it('is true only for groups containing a region with its own setting', () => {
    const withGermanySet = catalog.map((r) =>
      r.id === germany.id ? { ...r, explicit: true } : r,
    )
    expect(groupRegionsForTree(withGermanySet).map(groupHasExplicit)).toEqual([
      false,
      true,
    ])
  })
})
