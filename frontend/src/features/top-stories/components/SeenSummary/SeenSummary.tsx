import { useSeenSummary } from './useSeenSummary'
import type { UseSeenSummaryArgs } from './useSeenSummary'

export type SeenSummaryProps = UseSeenSummaryArgs

/** The "6 new · 1 updated since Fri 20 Nov" pill. Hidden for a first-time
 * reader. */
export const SeenSummary = (props: SeenSummaryProps) => {
  const label = useSeenSummary(props)

  if (label === null) return null

  return (
    <p
      role="status"
      className="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm"
    >
      <span aria-hidden="true" className="size-2 rounded-full bg-gold" />
      {label}
    </p>
  )
}
