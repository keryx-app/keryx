import { Link } from '@tanstack/react-router'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'

import { useUserMenu } from './useUserMenu'

export const UserMenu = () => {
  const { user, isLoading, isAuthenticated, logout } = useUserMenu()

  if (isLoading) return null

  if (isAuthenticated) {
    return (
      <div className="flex items-center gap-2">
        <Avatar>
          <AvatarFallback>{user?.email.charAt(0).toUpperCase()}</AvatarFallback>
        </Avatar>
        <Button
          variant="outline"
          size="sm"
          nativeButton={false}
          render={<Link to="/news" />}
        >
          Open your feed
        </Button>
        <Button variant="outline" size="sm" onClick={logout}>
          Logout
        </Button>
      </div>
    )
  }

  return (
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
  )
}
