import { useCallback } from 'react'
import type { MouseEvent } from 'react'

import type { ReaderEventSource } from '@/api/openapi'
import { sendEntryOpen } from '@/api/readerEvents'

const MIDDLE_BUTTON = 1

export type OpenLinkProps = {
  onClick: () => void
  onAuxClick: (event: MouseEvent<HTMLAnchorElement>) => void
}

/**
 * Records article opens from `source`. Spread `openLinkProps(entryId)` onto
 * the article's link. A plain or ctrl/cmd-click fires `click`; a
 * middle-click fires only `auxclick`. Right-click fires `auxclick` too in
 * Chromium, so only the middle button counts there. Failures are swallowed:
 * the link always opens. Shared because news, the Briefing and Top stories
 * all track opens, and a feature can't import another feature's hooks.
 */
export const useTrackOpen = (source: ReaderEventSource) => {
  const trackOpen = useCallback(
    (entryId: string) => {
      sendEntryOpen(entryId, source).catch(() => {})
    },
    [source],
  )

  const openLinkProps = useCallback(
    (entryId: string): OpenLinkProps => ({
      onClick: () => trackOpen(entryId),
      onAuxClick: (event) => {
        if (event.button === MIDDLE_BUTTON) trackOpen(entryId)
      },
    }),
    [trackOpen],
  )

  return { openLinkProps }
}
