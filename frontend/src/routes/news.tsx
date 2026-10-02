import { createFileRoute } from '@tanstack/react-router'

import { RequireAuth } from '@/features/user/components/RequireAuth'
import { NewsTabs } from '@/features/news/components/NewsTabs'
import { TopicsButton } from '@/features/tags/components/TopicsButton'

export const Route = createFileRoute('/news')({
  validateSearch: (search: Record<string, unknown>): { tagId?: string } => ({
    tagId: typeof search.tagId === 'string' ? search.tagId : undefined,
  }),
  component: NewsPage,
})

function NewsPage() {
  return (
    <RequireAuth>
      <div className="p-8">
        <div className="mb-6 flex items-center justify-between">
          <h1 className="text-2xl font-bold">News</h1>
          <div className="flex items-center gap-2">
            <TopicsButton />
          </div>
        </div>
        <NewsTabs />
      </div>
    </RequireAuth>
  )
}
