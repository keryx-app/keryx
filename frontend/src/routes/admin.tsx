import { createFileRoute } from '@tanstack/react-router'

import { RequireSuperuser } from '@/features/user/components/RequireSuperuser'
import { IngestStatsPanel } from '@/features/admin/components/IngestStatsPanel'
import { NewsSourceStatsTable } from '@/features/admin/components/NewsSourceStatsTable'

export const Route = createFileRoute('/admin')({
  component: AdminPage,
})

function AdminPage() {
  return (
    <RequireSuperuser>
      <div className="flex flex-col gap-10 p-8">
        <h1 className="text-2xl font-bold">Admin</h1>
        <section>
          <h2 className="mb-4 text-xl font-semibold">Tagging health</h2>
          <IngestStatsPanel />
        </section>
        <section>
          <h2 className="mb-4 text-xl font-semibold">News sources</h2>
          <NewsSourceStatsTable />
        </section>
      </div>
    </RequireSuperuser>
  )
}
