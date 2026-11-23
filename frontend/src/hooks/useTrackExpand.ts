import { useCallback } from 'react'

import type { ReaderEventSource } from '@/api/openapi'
import { sendStoryExpand } from '@/api/readerEvents'

/**
 * Records that the reader expanded a story from `source`. Failures are
 * swallowed: the expand always happens. Shared for the same reason as
 * useTrackOpen.
 */
export const useTrackExpand = (source: ReaderEventSource) => {
  const trackExpand = useCallback(
    (storyId: string) => {
      sendStoryExpand(storyId, source).catch(() => {})
    },
    [source],
  )

  return { trackExpand }
}
