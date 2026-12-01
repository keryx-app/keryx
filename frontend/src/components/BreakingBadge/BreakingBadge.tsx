import { cn } from '@/lib/utils'

/** The red frame around a breaking item in All news and Top stories
 * (KER-266). Shared so every list frames breaking news the same way. */
export const BREAKING_FRAME =
  'rounded-lg border-2 border-red-500 px-3 dark:border-red-400'

export type BreakingBadgeProps = {
  className?: string
}

/** "🚨 Breaking": marks breaking news under 24 hours old. Shared by All
 * news, Top stories and story pages, so it takes no feature's API type. */
export const BreakingBadge = ({ className }: BreakingBadgeProps) => (
  <span
    className={cn(
      'inline-flex flex-none items-center gap-1 rounded-full bg-red-600 px-2 py-0.5 text-xs font-semibold text-white dark:bg-red-500',
      className,
    )}
  >
    <span aria-hidden="true">🚨</span>
    Breaking
  </span>
)
