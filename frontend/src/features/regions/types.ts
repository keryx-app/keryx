import type { RegionOut } from '@/api/openapi'

// Shared by the regions hooks, helpers and components.

/** One area's card: the countries it groups, and how many have a level set. */
export type RegionArea = {
  area: RegionOut
  countries: RegionOut[]
  setCount: number
}
