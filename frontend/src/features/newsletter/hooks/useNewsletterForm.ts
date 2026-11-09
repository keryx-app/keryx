import { useMemo } from 'react'
import { useForm } from '@tanstack/react-form'

import type { NewsletterDraft } from '@/features/newsletter/types'
import { toDraft } from '@/features/newsletter/utils/newsletterDraft'

// The newsletter settings form. A factory (rather than useForm inline) so the
// fields component can be typed against the exact same form instance.
export const useNewsletterForm = (
  onSubmit: (draft: NewsletterDraft) => void,
) => {
  // Stable across renders: useForm re-applies its options every render, and a
  // fresh defaultValues object would overwrite the values loaded from the server.
  const defaultValues = useMemo(() => toDraft(null), [])
  return useForm({
    defaultValues,
    onSubmit: ({ value }) => onSubmit(value),
  })
}

export type NewsletterForm = ReturnType<typeof useNewsletterForm>
