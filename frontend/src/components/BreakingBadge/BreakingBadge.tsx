import { cn } from '@/lib/utils'

/** The thin red rule on the left edge of a breaking item in All news and
 * Top stories (KER-266). An inset shadow, not a border, so it never
 * clashes with a list's divider borders. Shared so every list marks
 * breaking news the same way. */
export const BREAKING_FRAME =
  'pl-3 shadow-[inset_3px_0_0_#ef4444] dark:shadow-[inset_3px_0_0_#f87171]'

export type BreakingBadgeProps = {
  /** `text` sits in a meta line (source, time); `chip` sits among a
   * story's topic chips. */
  variant?: 'text' | 'chip'
  className?: string
}

/** "Breaking" in red: marks breaking news under 24 hours old. Shared by All
 * news, Top stories and story pages, so it takes no feature's API type. */
export const BreakingBadge = ({
  variant = 'text',
  className,
}: BreakingBadgeProps) => (
  <span
    className={cn(
      'font-semibold text-red-600 dark:text-red-400',
      variant === 'chip' &&
        'rounded-full border border-red-500 px-2.5 py-0.5 dark:border-red-400',
      className,
    )}
  >
    Breaking
  </span>
)
