import type { ReactNode } from 'react'

import {
  NavigationMenu as NavigationMenuRoot,
  NavigationMenuList,
} from '@/components/ui/navigation-menu'

export type NavigationMenuProps = {
  children?: ReactNode
  end?: ReactNode
}

export const NavigationMenu = ({ children, end }: NavigationMenuProps) => {
  return (
    <div className="flex items-center justify-between border-b border-border px-4 py-2">
      <NavigationMenuRoot>
        <NavigationMenuList>{children}</NavigationMenuList>
      </NavigationMenuRoot>
      {end}
    </div>
  )
}
