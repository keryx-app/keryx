import type { RegionOut, RegionPreference } from '@/api/openapi'
import { cn } from '@/lib/utils'

const OPTIONS: { value: RegionPreference; label: string }[] = [
  { value: 'fewer', label: 'Fewer' },
  { value: 'normal', label: 'Normal' },
  { value: 'priority', label: 'Priority' },
]

// `set` is a level the user chose; `default` is Normal on a region they
// haven't touched.
type OptionState = 'set' | 'default' | 'off'

const optionState = (
  region: Pick<RegionOut, 'preference'>,
  value: RegionPreference,
): OptionState => {
  if (region.preference !== value) return 'off'
  return value === 'normal' ? 'default' : 'set'
}

const STATE_CLASSES: Record<OptionState, string> = {
  off: 'text-muted-foreground hover:text-foreground',
  default: 'bg-background text-foreground',
  set: 'border-foreground/50 bg-background text-foreground shadow-sm',
}

const PRIORITY_SET_CLASSES =
  'border-amber-500/70 bg-amber-500/15 text-amber-800 shadow-sm dark:text-amber-300'

export type RegionLevelControlProps = {
  region: Pick<RegionOut, 'name' | 'preference'>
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
            option.value === 'priority' && state === 'set'
              ? PRIORITY_SET_CLASSES
              : STATE_CLASSES[state],
          )}
        >
          {option.label}
        </button>
      )
    })}
  </div>
)
