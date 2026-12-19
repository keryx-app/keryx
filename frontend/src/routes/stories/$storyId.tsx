import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'

import { AskStoryButton } from '@/features/story-chat/components/AskStoryButton'
import { StoryChatPanel } from '@/features/story-chat/components/StoryChatPanel'
import { StoryPage } from '@/features/stories/components/StoryPage'
import { RequireAuth } from '@/features/user/components/RequireAuth'

export const Route = createFileRoute('/stories/$storyId')({
  component: StoryRoute,
})

/** The story page with story chat (KER-308): the "Ask about this story"
 * button sits in the page header through `StoryPage`'s `actions` slot, and
 * the chat docks beside the page on desktop (a bottom sheet on phones). */
function StoryRoute() {
  const { storyId } = Route.useParams()
  const [isChatOpen, setChatOpen] = useState(false)

  return (
    <RequireAuth>
      <div className="flex w-full flex-1">
        <div className="min-w-0 flex-1">
          <StoryPage
            storyId={storyId}
            actions={
              <AskStoryButton
                expanded={isChatOpen}
                onClick={() => setChatOpen((open) => !open)}
              />
            }
          />
        </div>
        <StoryChatPanel
          storyId={storyId}
          open={isChatOpen}
          onClose={() => setChatOpen(false)}
        />
      </div>
    </RequireAuth>
  )
}
