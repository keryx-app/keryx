import { MessageCircle } from 'lucide-react'

import { Button } from '@/components/ui/button'

export type AskStoryButtonProps = {
  onClick: () => void
  /** Whether the chat it opens is open now. */
  expanded: boolean
}

/** "Ask about this story": opens story chat from the story page header. */
export const AskStoryButton = ({ onClick, expanded }: AskStoryButtonProps) => (
  <Button
    variant="outline"
    size="sm"
    onClick={onClick}
    aria-expanded={expanded}
  >
    <MessageCircle aria-hidden="true" className="size-4" />
    Ask about this story
  </Button>
)
