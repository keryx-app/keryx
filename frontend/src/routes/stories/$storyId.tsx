import { createFileRoute } from '@tanstack/react-router'

import { StoryPage } from '@/features/stories/components/StoryPage'
import { RequireAuth } from '@/features/user/components/RequireAuth'

export const Route = createFileRoute('/stories/$storyId')({
  component: StoryRoute,
})

function StoryRoute() {
  const { storyId } = Route.useParams()
  return (
    <RequireAuth>
      <StoryPage storyId={storyId} />
    </RequireAuth>
  )
}
