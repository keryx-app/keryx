import { Link } from '@tanstack/react-router'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import {
  NavigationMenu as NavigationMenuRoot,
  NavigationMenuItem,
  NavigationMenuLink,
  NavigationMenuList,
} from '@/components/ui/navigation-menu'

import { useNavigationMenu } from './useNavigationMenu'

export const NavigationMenu = () => {
  const { user, isLoading, isAuthenticated, logout } = useNavigationMenu()

  return (
    <div className="flex items-center justify-between border-b border-border px-4 py-2">
      <NavigationMenuRoot>
        <NavigationMenuList>
          <NavigationMenuItem>
            <NavigationMenuLink render={<Link to="/" />}>
              Home
            </NavigationMenuLink>
          </NavigationMenuItem>
        </NavigationMenuList>
      </NavigationMenuRoot>

      {!isLoading &&
        (isAuthenticated ? (
          <div className="flex items-center gap-2">
            <Avatar>
              <AvatarFallback>
                {user?.email.charAt(0).toUpperCase()}
              </AvatarFallback>
            </Avatar>
            <Button variant="outline" size="sm" onClick={logout}>
              Logout
            </Button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              nativeButton={false}
              render={<Link to="/auth/login" search={{ next: undefined }} />}
            >
              Sign In
            </Button>
            <Button
              size="sm"
              nativeButton={false}
              render={<Link to="/auth/signup" />}
            >
              Register
            </Button>
          </div>
        ))}
    </div>
  )
}
