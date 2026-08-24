import { Link, Outlet, createFileRoute } from '@tanstack/react-router'

import { RequireSuperuser } from '@/features/user/components/RequireSuperuser'

export const Route = createFileRoute('/admin')({
  component: AdminLayout,
})

function AdminLayout() {
  return (
    <RequireSuperuser>
      <div className="flex flex-col gap-6 p-8">
        <h1 className="text-2xl font-bold">Admin</h1>
        <nav className="flex gap-4 border-b border-border">
          <Link
            to="/admin/tags"
            className="border-b-2 border-transparent px-1 pb-2 text-sm font-medium text-muted-foreground hover:text-foreground"
            activeProps={{ className: 'border-primary text-foreground' }}
          >
            Tagging health
          </Link>
          <Link
            to="/admin/sources"
            className="border-b-2 border-transparent px-1 pb-2 text-sm font-medium text-muted-foreground hover:text-foreground"
            activeProps={{ className: 'border-primary text-foreground' }}
          >
            News sources
          </Link>
        </nav>
        <Outlet />
      </div>
    </RequireSuperuser>
  )
}
