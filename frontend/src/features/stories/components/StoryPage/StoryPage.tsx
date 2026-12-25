import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { ChevronLeft } from 'lucide-react'

import { BookmarkToggle } from '@/components/BookmarkToggle'
import { LoadingIndicator } from '@/components/LoadingIndicator'
import { ShareButton } from '@/components/ShareButton'
import { StoryTldr } from '@/components/StoryTldr'
import { Button } from '@/components/ui/button'

import { StoryUpdateItem } from '../StoryUpdateItem'
import { useStoryPage } from './useStoryPage'

export type StoryPageProps = {
  storyId: string
  timeZone?: string
  /** More header actions beside Share and Save, shown once the story has
   * loaded. The route fills it (story chat's "Ask about this story"), so
   * this feature never imports another. */
  actions?: ReactNode
}

const CHIP = 'rounded-full border border-border px-2.5 py-0.5'

/** A story's landing page: its title, its TLDR when it has one (KER-285),
 * then every update newest first, so it reads as the story developed. */
export const StoryPage = ({ storyId, timeZone, actions }: StoryPageProps) => {
  const {
    story,
    isLoading,
    isError,
    isNotFound,
    retry,
    meta,
    updates,
    latestId,
    toggleBookmark,
    isStorySaved,
    toggleStorySaved,
    shareUrl,
  } = useStoryPage({ storyId })

  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-6 sm:py-8">
      <Link
        to="/news"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-foreground/80 hover:text-foreground"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        Back to News
      </Link>

      {isLoading && <LoadingIndicator label="Loading story" />}

      {isNotFound && (
        <div className="mt-10 text-center">
          <h1 className="text-2xl font-semibold tracking-tight">
            This story isn't available
          </h1>
          <p className="mt-2 text-muted-foreground">
            It may have been merged into a bigger story.
          </p>
        </div>
      )}

      {isError && (
        <div className="mt-10 text-center">
          <p className="text-muted-foreground">Couldn't load this story.</p>
          <Button variant="outline" className="mt-4" onClick={retry}>
            Try again
          </Button>
        </div>
      )}

      {story && (
        <>
          <p className="mt-6 text-xs font-semibold tracking-wider text-muted-foreground uppercase">
            Story
          </p>
          {/* The actions sit beside the title only when this column is wide
           * enough, and under it otherwise (KER-313). A container query, as
           * the docked chat narrows the column on wide screens too. */}
          <div className="@container mt-2">
            <div className="flex flex-col gap-3 @2xl:flex-row @2xl:items-start @2xl:justify-between">
              <h1 className="text-3xl leading-tight font-bold tracking-tight sm:text-4xl">
                {story.title}
              </h1>
              <div className="flex flex-none flex-wrap items-center gap-1 @2xl:mt-2.5 @2xl:justify-end">
                {actions}
                <ShareButton
                  url={shareUrl}
                  title={story.title ?? 'A story on Keryx'}
                  label="Share story"
                  variant="labelled"
                />
                <BookmarkToggle
                  pressed={isStorySaved}
                  onToggle={toggleStorySaved}
                  label={
                    isStorySaved ? 'Remove story bookmark' : 'Bookmark story'
                  }
                />
              </div>
            </div>
          </div>
          <div className="mt-3.5 flex flex-wrap items-center gap-2 text-[13px]">
            {story.tags.map((tag) => (
              <span key={tag.id} className={`${CHIP} text-foreground/80`}>
                {tag.name}
              </span>
            ))}
            {story.regions.map((region) => (
              <span key={region.id} className={`${CHIP} text-muted-foreground`}>
                {region.name}
              </span>
            ))}
            <span className="text-muted-foreground">{meta}</span>
          </div>
          {story.tldr && <StoryTldr text={story.tldr} className="mt-6" />}
          <ol aria-label="Updates, newest first" className="mt-8">
            {updates.map((update, index) => (
              <StoryUpdateItem
                key={update.id}
                update={update}
                isLatest={update.id === latestId && updates.length > 1}
                isLast={index === updates.length - 1}
                onToggleBookmark={toggleBookmark}
                timeZone={timeZone}
              />
            ))}
          </ol>
        </>
      )}
    </main>
  )
}
