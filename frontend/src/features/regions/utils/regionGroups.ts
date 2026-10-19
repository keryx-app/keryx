import type { RegionOut, RegionPreference } from '@/api/openapi'
import type { RegionArea } from '@/features/regions/types'

// What each level does to the feed, in plain words. The underlying priors
// (+1.0 / 0.0 / -0.5) live in prior(r) in backend/api/crud/news_scoring.py.
export const LEVEL_EFFECTS: Record<RegionPreference, string> = {
  fewer: 'Fewer stories',
  normal: 'Default',
  priority: 'More stories',
}

// Clicking the level a region already has sets it back to Normal.
export const nextLevel = (
  current: RegionPreference,
  clicked: RegionPreference,
): RegionPreference => (clicked === current ? 'normal' : clicked)

const byName = (a: RegionOut, b: RegionOut) => a.name.localeCompare(b.name)

export const listAlliances = (regions: RegionOut[]): RegionOut[] =>
  regions.filter((r) => r.kind === 'alliance').sort(byName)

// A country's parent is its area, used only to group countries for display:
// an area has no level of its own and nothing inherits from it.
export const groupCountriesByArea = (regions: RegionOut[]): RegionArea[] =>
  regions
    .filter((r) => r.kind === 'area')
    .sort(byName)
    .map((area) => {
      const countries = regions
        .filter((r) => r.kind === 'country' && r.parent_id === area.id)
        .sort(byName)
      return {
        area,
        countries,
        setCount: countries.filter((c) => c.preference !== 'normal').length,
      }
    })
