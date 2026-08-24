import { createFileRoute } from '@tanstack/react-router'

import { IngestStatsPanel } from '@/features/admin/components/IngestStatsPanel'

export const Route = createFileRoute('/admin/tags')({
  component: AdminTagsPage,
})

function AdminTagsPage() {
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold">Tagging health</h2>
      <IngestStatsPanel />
    </section>
  )
}
