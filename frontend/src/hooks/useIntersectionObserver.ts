import { useEffect, useRef } from 'react'
import type { RefObject } from 'react'

export type UseIntersectionObserverArgs = {
  onIntersect: () => void
  enabled?: boolean
}

/**
 * Observes a sentinel element and calls `onIntersect` whenever it enters the
 * viewport. Pass `enabled: false` to stop observing (and disconnect any
 * existing observer) without unmounting the sentinel — e.g. while a fetch
 * triggered by a previous intersection is still in flight.
 */
export const useIntersectionObserver = ({
  onIntersect,
  enabled = true,
}: UseIntersectionObserverArgs): RefObject<HTMLDivElement | null> => {
  const targetRef = useRef<HTMLDivElement>(null)
  // Keep the latest callback in a ref so the effect below doesn't need to
  // resubscribe every time the caller passes a new function identity.
  const onIntersectRef = useRef(onIntersect)
  onIntersectRef.current = onIntersect

  useEffect(() => {
    if (!enabled) return

    const target = targetRef.current
    if (!target) return

    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) onIntersectRef.current()
    })
    observer.observe(target)

    return () => observer.disconnect()
  }, [enabled])

  return targetRef
}
