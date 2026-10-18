import type { RegionPreference } from '@/api/openapi'
import { RegionGroupCard } from '@/features/regions/components/RegionGroupCard'
import { groupHasExplicit } from '@/features/regions/components/RegionPreferences'
import type {
  RegionPreferenceTag,
  RegionTreeGroup,
} from '@/features/regions/components/RegionPreferences'

export type RegionTreeProps = {
  groups: RegionTreeGroup<RegionPreferenceTag>[]
  isLoading: boolean
  onLevelChange: (id: string, level: RegionPreference) => void
  onClear: (id: string) => void
}

export const RegionTree = ({
  groups,
  isLoading,
  onLevelChange,
  onClear,
}: RegionTreeProps) => {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading regions…</p>
  }

  const anyExplicit = groups.some(groupHasExplicit)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-border bg-card px-4 py-3 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-2">
          <span
            aria-hidden="true"
            className="h-4 w-7 rounded border border-amber-500/70 bg-amber-500/15"
          />
          Set here
        </span>
        <span className="inline-flex items-center gap-2">
          <span
            aria-hidden="true"
            className="h-4 w-7 rounded border border-dashed border-amber-500/70"
          />
          Inherited from a broader region
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="font-mono">+1.0 / 0.0 / −0.5</span>
          Weight each level adds to a story's score
        </span>
      </div>
      {groups.map((group, index) => (
        <RegionGroupCard
          key={group.broadRegion.id}
          group={group}
          defaultOpen={groupHasExplicit(group) || (!anyExplicit && index === 0)}
          onLevelChange={onLevelChange}
          onClear={onClear}
        />
      ))}
    </div>
  )
}
