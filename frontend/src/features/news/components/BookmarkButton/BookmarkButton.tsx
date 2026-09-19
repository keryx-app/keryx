import { Bookmark } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { useBookmarkButton } from './useBookmarkButton'

export type BookmarkButtonProps = {
  newsEntryId: string
  bookmarked: boolean
}

export const BookmarkButton = ({
  newsEntryId,
  bookmarked,
}: BookmarkButtonProps) => {
  const { isBookmarked, toggleBookmark } = useBookmarkButton({
    newsEntryId,
    bookmarked,
  })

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
