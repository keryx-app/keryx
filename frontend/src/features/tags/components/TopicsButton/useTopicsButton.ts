import { useState } from 'react'

import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'

export const useTopicsButton = () => {
  const [open, setOpenState] = useState(false)
  const { tags, isLoading, setPreference, save, isSaving, resync } =
    useTopicPreferences({
      enabled: open,
      onSaved: () => setOpenState(false),
    })

  const setOpen = (nextOpen: boolean) => {
    // Re-pull the server state when reopening so a prior unsaved edit that was
    // dismissed doesn't linger in the pending map.
    if (nextOpen) resync()
    setOpenState(nextOpen)
  }

  return { open, setOpen, tags, isLoading, setPreference, save, isSaving }
}
