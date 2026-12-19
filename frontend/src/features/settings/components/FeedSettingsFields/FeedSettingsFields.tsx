import { Switch } from '@/components/ui/switch'

import type { FeedSettingKey } from './useFeedSettingsFields'
import { useFeedSettingsFields } from './useFeedSettingsFields'

const SETTINGS: { key: FeedSettingKey; label: string; description: string }[] =
  [
    {
      key: 'include_breaking_news',
      label: 'Include breaking news',
      description:
        "Show major breaking events (disasters, attacks, wars) even from regions you don't follow.",
    },
    {
      key: 'hide_paywalled',
      label: 'Hide paywalled articles',
      description:
        'All news skips stories you can only read with a subscription.',
    },
  ]

// Only mounted on the Feed tab, so its query runs only there.
export const FeedSettingsFields = () => {
  const { value, setValue, isLoading, isError, isSaving, saveFailed } =
    useFeedSettingsFields()

  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading…</p>
  }
  if (isError) {
    return (
      <p role="alert" className="text-sm text-destructive">
        Couldn't load your feed settings.
      </p>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      {SETTINGS.map(({ key, label, description }) => (
        <label
          key={key}
          className="flex items-start justify-between gap-4 rounded-lg border p-4"
        >
          <span>
            <span className="block text-sm font-medium">{label}</span>
            <span className="block text-sm text-muted-foreground">
              {description}
            </span>
          </span>
          <Switch
            className="shrink-0"
            checked={value(key)}
            onCheckedChange={(next) => setValue(key, next)}
            disabled={isSaving}
          />
        </label>
      ))}
      {saveFailed && (
        <p role="alert" className="text-sm text-destructive">
          Couldn't save. Try again.
        </p>
      )}
    </div>
  )
}
