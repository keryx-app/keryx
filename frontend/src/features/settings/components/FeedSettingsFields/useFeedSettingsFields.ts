import type { FeedSettingsOut } from '@/api/openapi'

import { useFeedSettingsQuery } from '../../api/queries/useFeedSettingsQuery'
import { useUpdateFeedSettingsMutation } from '../../api/mutations/useUpdateFeedSettingsMutation'

export type FeedSettingKey = keyof FeedSettingsOut

const DEFAULTS: FeedSettingsOut = {
  include_breaking_news: true,
  hide_paywalled: false,
}

// Each switch saves as soon as it's flipped, so the Feed tab has no
// Save/Discard. While a save is in flight, the switch it changes shows the
// new value.
export const useFeedSettingsFields = () => {
  const query = useFeedSettingsQuery()
  const mutation = useUpdateFeedSettingsMutation()

  const value = (key: FeedSettingKey): boolean => {
    const saved = query.data?.[key] ?? DEFAULTS[key]
    if (!mutation.isPending) return saved
    return mutation.variables[key] ?? saved
  }

  const setValue = (key: FeedSettingKey, next: boolean) =>
    mutation.mutate({ [key]: next })

  return {
    value,
    setValue,
    isLoading: query.isLoading,
    isError: query.isError,
    isSaving: mutation.isPending,
    saveFailed: mutation.isError,
  }
}
