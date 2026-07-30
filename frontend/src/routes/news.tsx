import { createFileRoute } from '@tanstack/react-router'

import { RequireAuth } from '@/features/user/components/RequireAuth'
import { NewsTable } from '@/features/news/components/NewsTable'

export const Route = createFileRoute('/news')({
  component: NewsPage,
})

function NewsPage() {
  return (
    <RequireAuth>
      <div className="p-8">
        <h1 className="mb-6 text-2xl font-bold">News</h1>
        <NewsTable />
      </div>
    </RequireAuth>
  )
}
