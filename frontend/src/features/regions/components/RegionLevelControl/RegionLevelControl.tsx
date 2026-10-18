import type { RegionPreference } from '@/api/openapi'
import type { RegionPreferenceTag } from '@/features/regions/components/RegionPreferences'
import { cn } from '@/lib/utils'

const OPTIONS: { value: RegionPreference; label: string }[] = [
  { value: 'fewer', label: 'Fewer' },
  { value: 'normal', label: 'Normal' },
  { value: 'priority', label: 'Priority' },
]

type OptionState = 'set' | 'inherited' | 'default' | 'off'

const optionState = (
  region: RegionPreferenceTag,
  value: RegionPreference,
): OptionState => {
  if (region.effective !== value) return 'off'
  if (region.explicit) return 'set'
  return region.inherited ? 'inherited' : 'default'
}

const STATE_CLASSES: Record<OptionState, string> = {
  off: 'text-muted-foreground hover:text-foreground',
  default: 'bg-background text-foreground',
  set: 'border-foreground/50 bg-background text-foreground shadow-sm',
  inherited: 'border-dashed border-foreground/40 text-foreground',
}

const PRIORITY_CLASSES: Partial<Record<OptionState, string>> = {
  set: 'border-amber-500/70 bg-amber-500/15 text-amber-800 shadow-sm dark:text-amber-300',
  inherited:
    'border-dashed border-amber-500/70 text-amber-800 dark:text-amber-300',
}

export type RegionLevelControlProps = {
  region: RegionPreferenceTag
  onChange: (level: RegionPreference) => void
}

export const RegionLevelControl = ({
  region,
  onChange,
}: RegionLevelControlProps) => (
  <div
    role="group"
    aria-label={`${region.name} level`}
    className="inline-flex shrink-0 gap-0.5 rounded-md bg-muted p-0.5"
  >
    {OPTIONS.map((option) => {
      const state = optionState(region, option.value)
      return (
        <button
          key={option.value}
          type="button"
          aria-label={`${region.name}: ${option.label}`}
          aria-pressed={state !== 'off'}
          data-state={state}
          onClick={() => onChange(option.value)}
          className={cn(
            'min-w-16 cursor-pointer rounded border border-transparent px-2.5 py-1 text-xs font-medium',
            'transition-colors outline-none select-none focus-visible:ring-2 focus-visible:ring-ring',
            (option.value === 'priority' && PRIORITY_CLASSES[state]) ||
              STATE_CLASSES[state],
          )}
        >
          {option.label}
        </button>
      )
    })}
  </div>
)
