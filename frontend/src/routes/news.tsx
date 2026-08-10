import { createFileRoute } from '@tanstack/react-router'

import { RequireAuth } from '@/features/user/components/RequireAuth'
import { NewsList } from '@/features/news/components/NewsList'
import { NewsSourceButton } from '@/features/news/components/NewsSourceButton'
import { TopicsButton } from '@/features/tags/components/TopicsButton'

export const Route = createFileRoute('/news')({
  component: NewsPage,
})

function NewsPage() {
  return (
    <RequireAuth>
      <div className="p-8">
        <div className="mb-6 flex items-center justify-between">
          <h1 className="text-2xl font-bold">News</h1>
          <div className="flex items-center gap-2">
            <NewsSourceButton />
            <TopicsButton />
          </div>
        </div>
        <NewsList />
      </div>
    </RequireAuth>
  )
}
