import type { ReactNode } from 'react'

import type { Tier } from '../../utils/briefingView'

export type BriefingTierProps = {
  id: Tier
  label: string
  description: string
  children: ReactNode
}

export const BriefingTier = ({
  id,
  label,
  description,
  children,
}: BriefingTierProps) => {
  const headingId = `briefing-${id}-heading`
  return (
    <section
      id={`briefing-${id}`}
      aria-labelledby={headingId}
      className="mt-10 scroll-mt-6"
    >
      <div className="flex flex-wrap items-baseline gap-x-3.5 gap-y-1 border-b border-border pb-3">
        <h3
          id={headingId}
          className="text-[13px] font-semibold uppercase tracking-[0.08em]"
        >
          {label}
        </h3>
        <span className="text-[13px] text-muted-foreground">{description}</span>
      </div>
      {children}
    </section>
  )
}
