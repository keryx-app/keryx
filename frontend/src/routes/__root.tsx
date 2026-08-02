import { Link, Outlet, createRootRoute } from '@tanstack/react-router'
import { TanStackRouterDevtoolsPanel } from '@tanstack/react-router-devtools'
import { TanStackDevtools } from '@tanstack/react-devtools'

import { NavigationMenu } from '@/components/layout'
import { ThemeToggle } from '@/components/ThemeToggle'
import {
  NavigationMenuItem,
  NavigationMenuLink,
} from '@/components/ui/navigation-menu'
import { NewsNavItem } from '@/features/news/components/NewsNavItem'
import { UserMenu } from '@/features/user/components/UserMenu'

import '../styles.css'

export const Route = createRootRoute({
  component: RootComponent,
})

function RootComponent() {
  return (
    <div className="flex min-h-dvh flex-col">
      <NavigationMenu
        end={
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <UserMenu />
          </div>
        }
      >
        <NavigationMenuItem>
          <NavigationMenuLink render={<Link to="/" />}>Home</NavigationMenuLink>
        </NavigationMenuItem>
        <NewsNavItem />
      </NavigationMenu>
      <main className="flex-1">
        <Outlet />
      </main>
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
