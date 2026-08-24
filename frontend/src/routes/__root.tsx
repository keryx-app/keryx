import { Link, Outlet, createRootRoute } from '@tanstack/react-router'
import { TanStackRouterDevtoolsPanel } from '@tanstack/react-router-devtools'
import { TanStackDevtools } from '@tanstack/react-devtools'

import { AppVersion } from '@/components/AppVersion'
import { NavigationMenu } from '@/components/layout'
import { ThemeToggle } from '@/components/ThemeToggle'
import { AdminNavButton } from '@/features/admin/components/AdminNavButton'
import { UserMenu } from '@/features/user/components/UserMenu'

import '../styles.css'

export const Route = createRootRoute({
  component: RootComponent,
})

function RootComponent() {
  return (
    <div className="flex min-h-screen flex-col">
      <NavigationMenu
        start={
          <Link to="/" className="text-lg font-bold text-foreground">
            Keryx
          </Link>
        }
        end={
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <AdminNavButton />
            <UserMenu />
          </div>
        }
      />
      <Outlet />
      <footer className="mt-auto p-4 text-center text-xs text-muted-foreground">
        <AppVersion />
      </footer>
      <TanStackDevtools
        config={{
          position: 'bottom-right',
        }}
        plugins={[
          {
            name: 'TanStack Router',
            render: <TanStackRouterDevtoolsPanel />,
          },
        ]}
      />
    </div>
  )
}
