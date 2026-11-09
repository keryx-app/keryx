import { useEffect } from 'react'
import { useStore } from '@tanstack/react-form'

import { useDisableNewsletterMutation } from '@/features/newsletter/api/mutations/useDisableNewsletterMutation'
import { useUpdateNewsletterPreferenceMutation } from '@/features/newsletter/api/mutations/useUpdateNewsletterPreferenceMutation'
import { useNewsletterPreferenceQuery } from '@/features/newsletter/api/queries/useNewsletterPreferenceQuery'
import { useNewsletterForm } from '@/features/newsletter/hooks/useNewsletterForm'
import { formatNextSend } from '@/features/newsletter/utils/formatNextSend'
import {
  sameDraft,
  toDraft,
  toPayload,
} from '@/features/newsletter/utils/newsletterDraft'

type UseNewsletterPreferencesOptions = {
  /** Gates the request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
}

// The Newsletter tab's state, in the same { save, resync, isSaving, isDirty }
// shape the preferences page uses for every tab. Saving Off deletes the
// preference; anything else replaces it.
export const useNewsletterPreferences = ({
  enabled = true,
}: UseNewsletterPreferencesOptions = {}) => {
  const { data, isLoading } = useNewsletterPreferenceQuery({ enabled })
  const update = useUpdateNewsletterPreferenceMutation()
  const disable = useDisableNewsletterMutation()

  const form = useNewsletterForm((draft) => {
    if (draft.frequency === 'off') disable.mutate()
    else update.mutate(toPayload(draft))
  })

  // keepDefaultValues: useForm re-applies its (initial) defaultValues option
  // each render and would otherwise revert a reset to the server values.
  // Load (and, after a save, reload) what the server stores. The mutations
  // write their result into the query cache, so this also runs after a save.
  useEffect(() => {
    if (data !== undefined)
      form.reset(toDraft(data), { keepDefaultValues: true })
  }, [data, form])

  const values = useStore(form.store, (state) => state.values)
  const saved = toDraft(data)

  return {
    form,
    isLoading,
    isDirty: data !== undefined && !sameDraft(values, saved),
    isSaving: update.isPending || disable.isPending,
    save: () => void form.handleSubmit(),
    resync: () => form.reset(saved, { keepDefaultValues: true }),
    nextSend: data ? formatNextSend(data.next_send_at, data.timezone) : null,
  }
}
