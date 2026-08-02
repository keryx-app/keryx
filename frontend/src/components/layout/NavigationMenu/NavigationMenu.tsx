import type { ReactNode } from 'react'

import {
  NavigationMenu as NavigationMenuRoot,
  NavigationMenuList,
} from '@/components/ui/navigation-menu'

export type NavigationMenuProps = {
  children?: ReactNode
  start?: ReactNode
  end?: ReactNode
}

export const NavigationMenu = ({
  children,
  start,
  end,
}: NavigationMenuProps) => {
  return (
    <div className="flex items-center justify-between border-b border-border px-4 py-2">
      <div className="flex items-center gap-4">
        {start}
        <NavigationMenuRoot>
          <NavigationMenuList>{children}</NavigationMenuList>
        </NavigationMenuRoot>
      </div>
      {end}
    </div>
  )
}
