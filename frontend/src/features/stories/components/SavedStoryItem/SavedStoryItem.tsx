import { Link } from '@tanstack/react-router'

import type { SavedStoryOut } from '@/api/openapi'
import { BookmarkToggle } from '@/components/BookmarkToggle'

import { useSavedStoryItem } from './useSavedStoryItem'

export type SavedStoryItemProps = {
  story: SavedStoryOut
}

/** One saved story in Bookmarked › Stories: its title (linking to the
 * story page), latest headline, update count and last activity, an Updated
 * marker when something new happened since the reader last opened it, and
 * a bookmark to unsave it. */
export const SavedStoryItem = ({ story }: SavedStoryItemProps) => {
  const { headline, meta, isUpdated, isBookmarked, toggleBookmark } =
    useSavedStoryItem({ story })

  return (
    <article className="flex items-start gap-3 py-4">
      <div className="min-w-0 flex-1">
        <Link
          to="/stories/$storyId"
          params={{ storyId: story.id }}
          className="text-lg leading-snug font-semibold tracking-tight text-foreground hover:underline"
        >
          {story.title}
        </Link>
        {headline && (
          <p className="mt-1 text-sm text-foreground/80">{headline}</p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
          <span>{meta}</span>
          {isUpdated && (
            <span className="rounded-full border border-dashed border-gold px-2.5 py-0.5 font-medium text-gold">
              Updated
            </span>
          )}
        </div>
      </div>
      <div className="flex-none">
        <BookmarkToggle
          pressed={isBookmarked}
          onToggle={toggleBookmark}
          label={`Remove story bookmark: ${story.title}`}
        />
      </div>
    </article>
  )
}
