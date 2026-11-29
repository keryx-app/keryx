import type { Period } from '@/api/openapi'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'

export const PERIOD_OPTIONS: { value: Period; label: string }[] = [
  { value: 'day', label: 'Past 24h' },
  { value: 'week', label: 'Past week' },
  { value: 'month', label: 'Past month' },
]

export type PeriodSwitchProps = {
  value: Period
  onChange: (period: Period) => void
}

/** The Past 24h / Past week / Past month segmented control. A radio group, so arrow
 * keys move the selection. The route owns the value (`?period`). */
export const PeriodSwitch = ({ value, onChange }: PeriodSwitchProps) => (
  <RadioGroup
    aria-label="Period"
    value={value}
    onValueChange={(next) => onChange(next as Period)}
    className="rounded-full p-1"
  >
    {PERIOD_OPTIONS.map((option) => (
      <RadioGroupItem
        key={option.value}
        value={option.value}
        className="rounded-full px-3.5 py-1.5 text-sm"
      >
        {option.label}
      </RadioGroupItem>
    ))}
  </RadioGroup>
)
