import { Bookmark } from 'lucide-react'

import type { NewsEntryOut } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { useBookmarkButton } from './useBookmarkButton'

export type BookmarkButtonProps = {
  entry: NewsEntryOut
}

export const BookmarkButton = ({ entry }: BookmarkButtonProps) => {
  const { isBookmarked, toggleBookmark } = useBookmarkButton({ entry })

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-xs"
      aria-label={isBookmarked ? 'Remove bookmark' : 'Add bookmark'}
      aria-pressed={isBookmarked}
      onClick={toggleBookmark}
      className={cn(isBookmarked && 'text-gold hover:text-gold')}
    >
      <Bookmark className={cn('size-4', isBookmarked && 'fill-current')} />
    </Button>
  )
}
