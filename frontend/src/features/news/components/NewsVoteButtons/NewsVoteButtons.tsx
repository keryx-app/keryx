import { ArrowBigDown, ArrowBigUp } from 'lucide-react'

import type { VoteType } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { useNewsVoteButtons } from './useNewsVoteButtons'

export type NewsVoteButtonsProps = {
  newsEntryId: string
  vote: VoteType | null
}

export const NewsVoteButtons = ({
  newsEntryId,
  vote,
}: NewsVoteButtonsProps) => {
  const { isUpvoted, isDownvoted, upvote, downvote } = useNewsVoteButtons({
    newsEntryId,
    vote,
  })

  return (
    <div className="flex flex-col items-center">
      <Button
        type="button"
        variant="ghost"
        size="icon-xs"
        aria-label="Upvote"
        aria-pressed={isUpvoted}
        onClick={upvote}
        className={cn(isUpvoted && 'text-primary hover:text-primary')}
      >
        <ArrowBigUp className={cn('size-4', isUpvoted && 'fill-current')} />
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon-xs"
        aria-label="Downvote"
        aria-pressed={isDownvoted}
        onClick={downvote}
        className={cn(isDownvoted && 'text-destructive hover:text-destructive')}
      >
        <ArrowBigDown className={cn('size-4', isDownvoted && 'fill-current')} />
      </Button>
    </div>
  )
}
