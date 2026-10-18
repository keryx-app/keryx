import type { RegionOut, RegionPreference } from '@/api/openapi'

export type InheritedLevel = {
  level: RegionPreference
  fromId: string
  fromName: string
}

export type RegionReach = { applied: number; total: number }

export type RegionPreferenceTag = RegionOut & {
  effective: RegionPreference
  inherited: InheritedLevel | null
  reach: RegionReach | null
}

export type LevelAction =
  { type: 'set'; level: RegionPreference } | { type: 'reset' }

export type RegionSource = {
  text: string
  tone: 'muted' | 'set' | 'override'
}

type RegionNode = Pick<RegionOut, 'id' | 'name' | 'kind' | 'parent_id'>

export type RegionTreeGroup<T extends RegionNode> = {
  broadRegion: T
  blocs: { bloc: T; members: T[] }[]
  unaffiliated: T[]
  countryCount: number
}

// What each level does to the feed, in plain words. The underlying priors
// (+1.0 / 0.0 / -0.5) live in prior(r) in backend/api/crud/news_scoring.py.
export const LEVEL_EFFECTS: Record<RegionPreference, string> = {
  fewer: 'Fewer stories',
  normal: 'Default',
  priority: 'More stories',
}

// Mirrors prior(r): walk up the parent chain and stop at the first ancestor
// with an explicit setting -- an explicit `normal` stops the walk too.
export const resolveInherited = (
  region: RegionNode,
  byId: Map<string, RegionNode>,
  explicitLevels: Map<string, RegionPreference>,
): InheritedLevel | null => {
  let parentId = region.parent_id
  while (parentId) {
    const parent = byId.get(parentId)
    if (!parent) return null
    const level = explicitLevels.get(parent.id)
    if (level !== undefined) {
      return { level, fromId: parent.id, fromName: parent.name }
    }
    parentId = parent.parent_id
  }
  return null
}

// Clicking the region's own explicit level clears it; any other click stores
// that level explicitly, even one the region already inherits.
export const nextAction = (
  region: Pick<RegionOut, 'explicit' | 'preference'>,
  level: RegionPreference,
): LevelAction =>
  region.explicit && region.preference === level
    ? { type: 'reset' }
    : { type: 'set', level }

export const describeSource = (
  region: Pick<RegionPreferenceTag, 'explicit' | 'preference' | 'inherited'>,
): RegionSource => {
  const { explicit, preference, inherited } = region
  if (!explicit) {
    return inherited
      ? { text: `Inherited from ${inherited.fromName}`, tone: 'muted' }
      : { text: 'Not set', tone: 'muted' }
  }
  if (!inherited) return { text: 'Set here', tone: 'set' }
  if (preference === inherited.level) {
    return { text: `Set here, same as ${inherited.fromName}`, tone: 'set' }
  }
  return { text: `Overrides ${inherited.fromName}`, tone: 'override' }
}

const hasAncestor = (
  region: RegionNode,
  ancestorId: string,
  byId: Map<string, RegionNode>,
): boolean => {
  let parentId = region.parent_id
  while (parentId) {
    if (parentId === ancestorId) return true
    parentId = byId.get(parentId)?.parent_id ?? null
  }
  return false
}

// Only for a bloc or broad region with its own setting: how many of the
// countries beneath it actually take that setting. The rest have one of their
// own, or inherit from a closer ancestor.
export const describeReach = (
  region: RegionNode & Pick<RegionOut, 'explicit'>,
  regions: (RegionNode & Pick<RegionPreferenceTag, 'explicit' | 'inherited'>)[],
): RegionReach | null => {
  if (!region.explicit || region.kind === 'country') return null
  const byId = new Map<string, RegionNode>(regions.map((r) => [r.id, r]))
  const countries = regions.filter(
    (r) => r.kind === 'country' && hasAncestor(r, region.id, byId),
  )
  if (countries.length === 0) return null
  const applied = countries.filter(
    (c) => !c.explicit && c.inherited?.fromId === region.id,
  ).length
  return { applied, total: countries.length }
}

export const groupRegionsForTree = <T extends RegionNode>(
  regions: T[],
): RegionTreeGroup<T>[] => {
  const byName = (a: T, b: T) => a.name.localeCompare(b.name)
  const childrenOf = (id: string) =>
    regions.filter((r) => r.parent_id === id).sort(byName)

  return regions
    .filter((r) => r.kind === 'broad_region')
    .sort(byName)
    .map((broadRegion) => {
      const children = childrenOf(broadRegion.id)
      const blocs = children
        .filter((r) => r.kind === 'bloc')
        .map((bloc) => ({
          bloc,
          members: childrenOf(bloc.id).filter((r) => r.kind === 'country'),
        }))
      const unaffiliated = children.filter((r) => r.kind === 'country')
      return {
        broadRegion,
        blocs,
        unaffiliated,
        countryCount:
          unaffiliated.length +
          blocs.reduce((count, b) => count + b.members.length, 0),
      }
    })
}

export const groupHasExplicit = <T extends RegionNode & { explicit: boolean }>(
  group: RegionTreeGroup<T>,
): boolean =>
  [
    group.broadRegion,
    ...group.blocs.flatMap((b) => [b.bloc, ...b.members]),
    ...group.unaffiliated,
  ].some((r) => r.explicit)
