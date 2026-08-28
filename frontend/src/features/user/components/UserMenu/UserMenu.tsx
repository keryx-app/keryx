import { Link } from '@tanstack/react-router'
import { ChevronDownIcon } from 'lucide-react'

import { Button, buttonVariants } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { AdminMenuItem } from '@/features/admin/components/AdminMenuItem'

import { useUserMenu } from './useUserMenu'

export const UserMenu = () => {
  const { user, isAuthenticated, logout } = useUserMenu()

  if (isAuthenticated) {
    return (
      <DropdownMenu>
        <DropdownMenuTrigger
          className={buttonVariants({ variant: 'outline', size: 'sm' })}
        >
          <span className="max-w-32 truncate">{user?.email ?? 'Account'}</span>
          <ChevronDownIcon />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem render={<Link to="/news" />}>
            My Feed
          </DropdownMenuItem>
          <AdminMenuItem />
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={logout}>Logout</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    )
  }

  return (
    <Button
      variant="ghost"
      size="sm"
      nativeButton={false}
      render={<Link to="/auth/login" search={{ next: undefined }} />}
    >
      Sign In
    </Button>
  )
}
