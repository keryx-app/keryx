import { Link, Outlet, createRootRoute } from '@tanstack/react-router'
import { TanStackRouterDevtoolsPanel } from '@tanstack/react-router-devtools'
import { TanStackDevtools } from '@tanstack/react-devtools'

import { NavigationMenu } from '@/components/layout'
import { ThemeToggle } from '@/components/ThemeToggle'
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
            <UserMenu />
          </div>
        }
      />
      <Outlet />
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
