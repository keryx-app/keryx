import { Link } from '@tanstack/react-router'
import { ArrowDown, ChevronLeft } from 'lucide-react'

import { LoadingIndicator } from '@/components/LoadingIndicator'
import { Button } from '@/components/ui/button'

import { StoryUpdateItem } from '../StoryUpdateItem'
import { useStoryPage } from './useStoryPage'

export type StoryPageProps = {
  storyId: string
  timeZone?: string
}

const CHIP = 'rounded-full border border-border px-2.5 py-0.5'

/** A story's landing page: its title, then every update oldest first, so
 * it reads as the story developed. */
export const StoryPage = ({ storyId, timeZone }: StoryPageProps) => {
  const {
    story,
    isLoading,
    isError,
    isNotFound,
    retry,
    meta,
    updates,
    latestId,
    jumpHref,
    toggleBookmark,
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
          <h1 className="mt-2 text-3xl leading-tight font-bold tracking-tight sm:text-4xl">
            {story.title}
          </h1>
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
          {jumpHref && (
            <a
              href={jumpHref}
              className="mt-3 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-foreground/80 hover:text-foreground"
            >
              Jump to the latest update
              <ArrowDown aria-hidden="true" className="size-3.5" />
            </a>
          )}

          <ol aria-label="Updates, oldest first" className="mt-8">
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
