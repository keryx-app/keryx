import { createFileRoute } from '@tanstack/react-router'

import { NewsSourceStatsTable } from '@/features/admin/components/NewsSourceStatsTable'

export const Route = createFileRoute('/admin/sources')({
  component: AdminSourcesPage,
})

function AdminSourcesPage() {
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold">News sources</h2>
      <NewsSourceStatsTable />
    </section>
  )
}
