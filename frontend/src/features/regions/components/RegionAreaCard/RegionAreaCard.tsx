import { ChevronRightIcon } from 'lucide-react'

import type { RegionPreference } from '@/api/openapi'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { RegionRow } from '@/features/regions/components/RegionRow'
import type { RegionArea } from '@/features/regions/types'

export type RegionAreaCardProps = {
  group: RegionArea
  onLevelChange: (id: string, level: RegionPreference) => void
}

// An area only groups countries, so its header has no level control. Cards
// start collapsed.
export const RegionAreaCard = ({
  group,
  onLevelChange,
}: RegionAreaCardProps) => {
  const { area, countries, setCount } = group
  return (
    <Collapsible className="overflow-hidden rounded-lg border border-border bg-card">
      <div className="flex items-center gap-3 px-4 py-3">
        <CollapsibleTrigger
          aria-label={`Toggle ${area.name}`}
          className="group grid size-9 shrink-0 cursor-pointer place-items-center rounded-md border border-border text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ChevronRightIcon className="size-4 transition-transform group-data-[panel-open]:rotate-90" />
        </CollapsibleTrigger>
        <h4 className="text-base font-semibold">{area.name}</h4>
        <span className="text-xs text-muted-foreground">
          {countries.length} {countries.length === 1 ? 'country' : 'countries'}
          {setCount > 0 && ` · ${setCount} set`}
        </span>
      </div>
      <CollapsiblePanel>
        <ul className="divide-y divide-border/60 border-t border-border">
          {countries.map((country) => (
            <li key={country.id}>
              <RegionRow region={country} onLevelChange={onLevelChange} />
            </li>
          ))}
        </ul>
      </CollapsiblePanel>
    </Collapsible>
  )
}
