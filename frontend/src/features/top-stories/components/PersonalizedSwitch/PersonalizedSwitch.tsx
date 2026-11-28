import { Switch } from '@/components/ui/switch'

export type PersonalizedSwitchProps = {
  checked: boolean
  onCheckedChange: (checked: boolean) => void
}

/** Ranks Top stories by the reader's interests (on) or only by how widely
 * they were covered (off). The route owns the value (`?personalized`). */
export const PersonalizedSwitch = ({
  checked,
  onCheckedChange,
}: PersonalizedSwitchProps) => (
  <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium">
    Personalized
    <Switch
      checked={checked}
      onCheckedChange={(next) => onCheckedChange(next)}
    />
  </label>
)
