import { cn } from '@/lib/utils'

/** The faint red wash behind a breaking item in All news and Top stories
 * (KER-266). Shared so every list marks breaking news the same way. */
export const BREAKING_FRAME =
  'rounded-lg bg-red-500/[0.06] px-3 dark:bg-red-400/[0.09]'

export type BreakingBadgeProps = {
  className?: string
}

/** An outlined red "Breaking" pill: marks breaking news under 24 hours
 * old. Shared by All news, Top stories and story pages, so it takes no
 * feature's API type. */
export const BreakingBadge = ({ className }: BreakingBadgeProps) => (
  <span
    className={cn(
      'inline-flex flex-none items-center rounded-full border border-red-600 px-1.5 text-[11.5px] font-semibold text-red-600 dark:border-red-400 dark:text-red-400',
      className,
    )}
  >
    Breaking
  </span>
)
