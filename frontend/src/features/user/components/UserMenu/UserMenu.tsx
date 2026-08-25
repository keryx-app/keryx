import { Link } from '@tanstack/react-router'
import { ChevronDownIcon } from 'lucide-react'

import { Button, buttonVariants } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { AdminMenuItem } from '@/features/admin/components/AdminMenuItem'

import { useUserMenu } from './useUserMenu'

export const UserMenu = () => {
  const { user, isAuthenticated, logout } = useUserMenu()

  if (isAuthenticated) {
    return (
      <div className="flex items-center gap-2">
        <DropdownMenu>
          <DropdownMenuTrigger
            className={buttonVariants({ variant: 'outline', size: 'sm' })}
          >
            <span className="max-w-32 truncate">
              {user?.email ?? 'Account'}
            </span>
            <ChevronDownIcon />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem render={<Link to="/news" />}>
              My Feed
            </DropdownMenuItem>
            <AdminMenuItem />
          </DropdownMenuContent>
        </DropdownMenu>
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
