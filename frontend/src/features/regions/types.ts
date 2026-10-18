import type { RegionOut, RegionPreference } from '@/api/openapi'

// Shared by the regions hooks, helpers and components.

/** The parts of a region the hierarchy helpers need. */
export type RegionNode = Pick<RegionOut, 'id' | 'name' | 'kind' | 'parent_id'>

/** The nearest ancestor with an explicit setting, and its level. */
export type InheritedLevel = {
  level: RegionPreference
  fromId: string
  fromName: string
}

/** For a bloc or broad region with its own setting: how many of its countries take it. */
export type RegionReach = { applied: number; total: number }

/**
 * A catalog region decorated with pending edits: `explicit`/`preference`
 * reflect unsaved changes, `effective` is the level scoring uses.
 */
export type RegionPreferenceTag = RegionOut & {
  effective: RegionPreference
  inherited: InheritedLevel | null
  reach: RegionReach | null
}

/** The source line under a region's name, and how it is styled. */
export type RegionSource = {
  text: string
  tone: 'muted' | 'set' | 'override'
}

/** One broad region's card: its blocs with their countries, then the rest. */
export type RegionTreeGroup<T extends RegionNode> = {
  broadRegion: T
  blocs: { bloc: T; members: T[] }[]
  unaffiliated: T[]
  countryCount: number
}
