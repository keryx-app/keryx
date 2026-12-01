import { useFeedSettingsQuery } from '../../api/queries/useFeedSettingsQuery'
import { useUpdateFeedSettingsMutation } from '../../api/mutations/useUpdateFeedSettingsMutation'

// Each switch saves as soon as it's flipped, so the Feed tab has no
// Save/Discard. While a save is in flight the switch shows the new value.
export const useFeedSettingsFields = () => {
  const query = useFeedSettingsQuery()
  const mutation = useUpdateFeedSettingsMutation()

  const saved = query.data?.hide_paywalled ?? false
  const hidePaywalled = mutation.isPending
    ? (mutation.variables.hide_paywalled ?? saved)
    : saved

  const setHidePaywalled = (next: boolean) =>
    mutation.mutate({ hide_paywalled: next })

  return {
    hidePaywalled,
    setHidePaywalled,
    isLoading: query.isLoading,
    isError: query.isError,
    isSaving: mutation.isPending,
    saveFailed: mutation.isError,
  }
}
