import { Link } from '@tanstack/react-router'

import {
  NavigationMenuItem,
  NavigationMenuLink,
} from '@/components/ui/navigation-menu'
import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

export const NewsNavItem = () => {
  const { isAuthenticated } = useCurrentUser()

  if (!isAuthenticated) return null

  return (
    <NavigationMenuItem>
      <NavigationMenuLink render={<Link to="/news" />}>
        News
      </NavigationMenuLink>
    </NavigationMenuItem>
  )
}
