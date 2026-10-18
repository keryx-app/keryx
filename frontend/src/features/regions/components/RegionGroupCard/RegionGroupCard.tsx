import { Fragment } from 'react'
import { ChevronRightIcon } from 'lucide-react'

import type { RegionPreference } from '@/api/openapi'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import type {
  RegionPreferenceTag,
  RegionTreeGroup,
} from '@/features/regions/components/RegionPreferences'
import { RegionRow } from '@/features/regions/components/RegionRow'

export type RegionGroupCardProps = {
  group: RegionTreeGroup<RegionPreferenceTag>
  defaultOpen: boolean
  onLevelChange: (id: string, level: RegionPreference) => void
  onClear: (id: string) => void
}

export const RegionGroupCard = ({
  group,
  defaultOpen,
  onLevelChange,
  onClear,
}: RegionGroupCardProps) => {
  const { broadRegion, blocs, unaffiliated, countryCount } = group
  const rowProps = { onLevelChange, onClear }
  return (
    <Collapsible
      defaultOpen={defaultOpen}
      className="overflow-hidden rounded-lg border border-border bg-card"
    >
      <div className="flex items-center gap-3 py-2 pl-4">
        <CollapsibleTrigger
          aria-label={`Toggle ${broadRegion.name}`}
          className="group grid size-9 shrink-0 cursor-pointer place-items-center rounded-md border border-border text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ChevronRightIcon className="size-4 transition-transform group-data-[panel-open]:rotate-90" />
        </CollapsibleTrigger>
        <div className="min-w-0 flex-1">
          <RegionRow
            region={broadRegion}
            nameAs="h3"
            meta={`${countryCount} countries`}
            {...rowProps}
          />
        </div>
      </div>
      <CollapsiblePanel>
        <ul className="divide-y divide-border/60 border-t border-border pl-4">
          {blocs.map(({ bloc, members }) => (
            <Fragment key={bloc.id}>
              <li>
                <RegionRow region={bloc} indent="bloc" {...rowProps} />
                {members.length === 0 && (
                  <p className="pb-3 pl-5 text-xs text-muted-foreground">
                    No country belongs to {bloc.name}. This setting only affects
                    stories about {bloc.name} as a group.
                  </p>
                )}
              </li>
              {members.map((member) => (
                <li key={member.id}>
                  <RegionRow region={member} indent="member" {...rowProps} />
                </li>
              ))}
            </Fragment>
          ))}
          {blocs.length > 0 && unaffiliated.length > 0 && (
            <li className="pt-3 pb-1 pl-5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
              Not in a bloc
            </li>
          )}
          {unaffiliated.map((country) => (
            <li key={country.id}>
              <RegionRow region={country} indent="bloc" {...rowProps} />
            </li>
          ))}
        </ul>
      </CollapsiblePanel>
    </Collapsible>
  )
}
