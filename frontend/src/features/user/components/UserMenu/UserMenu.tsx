import type { ReactNode } from 'react'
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

import { useUserMenu } from './useUserMenu'

export type UserMenuProps = {
  /** Extra items for the account menu, rendered after Preferences. The root route passes items owned by other features. */
  menuItems?: ReactNode
}

export const UserMenu = ({ menuItems }: UserMenuProps) => {
  const { isAuthenticated, logout } = useUserMenu()

  if (isAuthenticated) {
    return (
      <DropdownMenu>
        <DropdownMenuTrigger
          className={buttonVariants({ variant: 'outline', size: 'sm' })}
        >
          <span className="max-w-32 truncate">Account</span>
          <ChevronDownIcon />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem render={<Link to="/news" />}>
            My Feed
          </DropdownMenuItem>
          <DropdownMenuItem
            render={
              <Link to="/settings/preferences" search={{ tab: 'topics' }} />
            }
          >
            Preferences
          </DropdownMenuItem>
          {menuItems}
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={logout}>Logout</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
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
