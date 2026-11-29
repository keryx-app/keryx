import type { NewsEntryOut } from '@/api/openapi'
import { BookmarkToggle } from '@/components/BookmarkToggle'
import { useBookmark } from '@/hooks/useBookmark'

export type BookmarkButtonProps = {
  entry: NewsEntryOut
}

export const BookmarkButton = ({ entry }: BookmarkButtonProps) => {
  const { isBookmarked, toggleBookmark } = useBookmark({ entry })

  return (
    <BookmarkToggle
      pressed={isBookmarked}
      onToggle={toggleBookmark}
      label={isBookmarked ? 'Remove bookmark' : 'Add bookmark'}
    />
  )
}
