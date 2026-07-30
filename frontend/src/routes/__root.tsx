import { Link, Outlet, createRootRoute } from '@tanstack/react-router'
import { TanStackRouterDevtoolsPanel } from '@tanstack/react-router-devtools'
import { TanStackDevtools } from '@tanstack/react-devtools'

import { NavigationMenu } from '@/components/layout'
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
    <>
      <NavigationMenu end={<UserMenu />}>
        <NavigationMenuItem>
          <NavigationMenuLink render={<Link to="/" />}>Home</NavigationMenuLink>
        </NavigationMenuItem>
        <NewsNavItem />
      </NavigationMenu>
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
    </>
  )
}
