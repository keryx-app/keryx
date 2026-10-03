import { createFileRoute } from '@tanstack/react-router'

import { NewsFeedStatsTable } from '@/features/admin/components/NewsFeedStatsTable'

export const Route = createFileRoute('/admin/feeds')({
  component: AdminFeedsPage,
})

function AdminFeedsPage() {
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold">News feeds</h2>
      <NewsFeedStatsTable />
    </section>
  )
}
