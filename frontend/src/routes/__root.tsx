import { Link, Outlet, createRootRoute } from '@tanstack/react-router'
import { TanStackRouterDevtoolsPanel } from '@tanstack/react-router-devtools'
import { TanStackDevtools } from '@tanstack/react-devtools'

import { AppVersion } from '@/components/AppVersion'
import { NavigationMenu } from '@/components/layout'
import { ThemeToggle } from '@/components/ThemeToggle'
import { AdminMenuItem } from '@/features/admin/components/AdminMenuItem'
import { UserMenu } from '@/features/user/components/UserMenu'

import logo from '@/assets/logo.png'
import '../styles.css'

export const Route = createRootRoute({
  component: RootComponent,
})

function RootComponent() {
  return (
    <div className="flex min-h-screen flex-col">
      <NavigationMenu
        start={
          <Link
            to="/"
            className="flex items-center gap-2 text-lg font-bold text-foreground"
          >
            <img src={logo} alt="" className="h-6 w-6" />
            Keryx
          </Link>
        }
        end={
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <UserMenu menuItems={<AdminMenuItem />} />
          </div>
        }
      />
      <Outlet />
      <footer className="mt-auto p-4 text-center text-xs text-muted-foreground">
        <AppVersion />
      </footer>
      {import.meta.env.VITE_E2E !== 'true' && (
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
      )}
    </div>
  )
}
