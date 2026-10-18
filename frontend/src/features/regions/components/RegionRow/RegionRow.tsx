import type { RegionPreference } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import { RegionLevelControl } from '@/features/regions/components/RegionLevelControl'
import {
  LEVEL_WEIGHTS,
  describeSource,
} from '@/features/regions/components/RegionPreferences'
import type {
  RegionPreferenceTag,
  RegionSource,
} from '@/features/regions/components/RegionPreferences'
import { cn } from '@/lib/utils'

const INDENT = {
  none: 'pl-0',
  bloc: 'pl-5',
  member: 'pl-11',
} as const

const TONE: Record<RegionSource['tone'], string> = {
  muted: 'text-muted-foreground',
  set: 'text-foreground',
  override: 'font-medium text-amber-700 dark:text-amber-400',
}

export type RegionRowProps = {
  region: RegionPreferenceTag
  indent?: keyof typeof INDENT
  nameAs?: 'span' | 'h3'
  meta?: string
  onLevelChange: (id: string, level: RegionPreference) => void
  onClear: (id: string) => void
}

export const RegionRow = ({
  region,
  indent = 'none',
  nameAs: Name = 'span',
  meta,
  onLevelChange,
  onClear,
}: RegionRowProps) => {
  const source = describeSource(region)
  return (
    <div
      className={cn(
        'flex flex-wrap items-center gap-x-4 gap-y-2 py-2 pr-4',
        INDENT[indent],
      )}
    >
      <div className="flex min-w-48 flex-1 flex-col">
        <div className="flex items-center gap-2">
          <Name
            className={cn(
              Name === 'h3' ? 'text-base font-semibold' : 'text-sm',
              Name !== 'h3' &&
                (region.explicit ? 'font-semibold' : 'font-medium'),
            )}
          >
            {region.name}
          </Name>
          {region.kind === 'bloc' && (
            <span className="rounded border border-border px-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
              Bloc
            </span>
          )}
          {meta && (
            <span className="text-xs text-muted-foreground">{meta}</span>
          )}
        </div>
        <span className={cn('text-xs', TONE[source.tone])}>
          {source.text}
          {region.reach &&
            ` · applies to ${region.reach.applied} of ${region.reach.total} countries`}
        </span>
      </div>
      <span className="w-12 text-right font-mono text-xs text-muted-foreground">
        <span className="sr-only">Weight </span>
        {LEVEL_WEIGHTS[region.effective]}
      </span>
      <RegionLevelControl
        region={region}
        onChange={(level) => onLevelChange(region.id, level)}
      />
      <div className="flex w-14 justify-end">
        {region.explicit && (
          <Button
            variant="link"
            size="xs"
            aria-label={`Clear ${region.name}`}
            onClick={() => onClear(region.id)}
          >
            Clear
          </Button>
        )}
      </div>
    </div>
  )
}
