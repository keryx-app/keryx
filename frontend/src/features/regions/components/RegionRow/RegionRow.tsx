import type { RegionOut, RegionPreference } from '@/api/openapi'
import { RegionLevelControl } from '@/features/regions/components/RegionLevelControl'
import { LEVEL_EFFECTS } from '@/features/regions/utils/regionGroups'
import { cn } from '@/lib/utils'

export type RegionRowProps = {
  region: RegionOut
  onLevelChange: (id: string, level: RegionPreference) => void
}

export const RegionRow = ({ region, onLevelChange }: RegionRowProps) => {
  const isSet = region.preference !== 'normal'
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2">
      <span
        className={cn(
          'min-w-0 flex-1 text-sm sm:min-w-48',
          isSet ? 'font-semibold' : 'font-medium',
        )}
      >
        {region.name}
      </span>
      <span
        className={cn(
          'w-24 text-right text-xs',
          region.preference === 'priority'
            ? 'text-amber-700 dark:text-amber-400'
            : region.preference === 'fewer'
              ? 'text-foreground'
              : 'text-muted-foreground',
        )}
      >
        {LEVEL_EFFECTS[region.preference]}
      </span>
      <RegionLevelControl
        region={region}
        onChange={(level) => onLevelChange(region.id, level)}
      />
    </div>
  )
}
