import { Bookmark } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export type BookmarkToggleProps = {
  /** Whether the thing is saved: the icon is gold and filled. */
  pressed: boolean
  onToggle: () => void
  /** The button's accessible name, e.g. "Add bookmark" or "Save story". */
  label: string
}

/** The bookmark icon button articles and stories share. Presentational:
 * the caller owns the state and the request. */
export const BookmarkToggle = ({
  pressed,
  onToggle,
  label,
}: BookmarkToggleProps) => (
  <Button
    type="button"
    variant="ghost"
    size="icon-xs"
    aria-label={label}
    aria-pressed={pressed}
    onClick={onToggle}
    className={cn(pressed && 'text-gold hover:text-gold')}
  >
    <Bookmark className={cn('size-4', pressed && 'fill-current')} />
  </Button>
)
