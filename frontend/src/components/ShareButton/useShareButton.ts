import { useCallback, useEffect, useRef, useState } from 'react'

export type UseShareButtonArgs = {
  url: string
  title: string
}

const COPIED_FOR_MS = 2000

const canShareNatively = (): boolean =>
  typeof navigator !== 'undefined' && typeof navigator.share === 'function'

const isAbort = (error: unknown): boolean =>
  error instanceof DOMException && error.name === 'AbortError'

/** Share logic: the device's share sheet where the browser has one, else
 * the popover with Copy link. */
export const useShareButton = ({ url, title }: UseShareButtonArgs) => {
  const [open, setOpen] = useState(false)
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>(
    'idle',
  )
  const resetTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(
    () => () => {
      if (resetTimer.current) clearTimeout(resetTimer.current)
    },
    [],
  )

  const shareNatively = useCallback(async () => {
    try {
      await navigator.share({ title, url })
    } catch (error) {
      // Cancelling the share sheet is not an error. Anything else (no
      // share target, a permissions policy) falls back to the popover.
      if (!isAbort(error)) setOpen(true)
    }
  }, [title, url])

  const onOpenChange = useCallback(
    (next: boolean) => {
      if (next && canShareNatively()) {
        void shareNatively()
        return
      }
      setOpen(next)
      if (!next) setCopyState('idle')
    },
    [shareNatively],
  )

  const copy = useCallback(async () => {
    if (resetTimer.current) clearTimeout(resetTimer.current)
    try {
      await navigator.clipboard.writeText(url)
      setCopyState('copied')
      resetTimer.current = setTimeout(() => setCopyState('idle'), COPIED_FOR_MS)
    } catch {
      setCopyState('failed')
    }
  }, [url])

  return {
    open,
    onOpenChange,
    copy,
    copied: copyState === 'copied',
    copyFailed: copyState === 'failed',
  }
}
