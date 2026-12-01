import { Switch } from '@/components/ui/switch'

import { useFeedSettingsFields } from './useFeedSettingsFields'

// Only mounted on the Feed tab, so its query runs only there.
export const FeedSettingsFields = () => {
  const {
    hidePaywalled,
    setHidePaywalled,
    isLoading,
    isError,
    isSaving,
    saveFailed,
  } = useFeedSettingsFields()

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
      <label className="flex items-start justify-between gap-4 rounded-lg border p-4">
        <span>
          <span className="block text-sm font-medium">
            Hide paywalled articles
          </span>
          <span className="block text-sm text-muted-foreground">
            All news skips stories you can only read with a subscription.
          </span>
        </span>
        <Switch
          checked={hidePaywalled}
          onCheckedChange={setHidePaywalled}
          disabled={isSaving}
        />
      </label>
      {saveFailed && (
        <p role="alert" className="text-sm text-destructive">
          Couldn't save. Try again.
        </p>
      )}
    </div>
  )
}
