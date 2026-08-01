import { createFileRoute } from '@tanstack/react-router'

import { RequireAuth } from '@/features/user/components/RequireAuth'
import { NewsTable } from '@/features/news/components/NewsTable'
import { NewsSourceButton } from '@/features/news/components/NewsSourceButton'

export const Route = createFileRoute('/news')({
  component: NewsPage,
})

function NewsPage() {
  return (
    <RequireAuth>
      <div className="p-8">
        <div className="mb-6 flex items-center justify-between">
          <h1 className="text-2xl font-bold">News</h1>
          <NewsSourceButton />
        </div>
        <NewsTable />
      </div>
    </RequireAuth>
  )
}
