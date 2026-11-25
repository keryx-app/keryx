import { Link } from '@tanstack/react-router'

import { cn } from '@/lib/utils'

export type SettingsSidebarProps = {
  activeTab: 'topics' | 'regions' | 'entities' | 'newsletter'
}

export const SettingsSidebar = ({ activeTab }: SettingsSidebarProps) => {
  return (
    <nav
      className="flex w-48 shrink-0 flex-col gap-1"
      aria-label="Preferences sections"
    >
      <Link
        to="/settings/preferences"
        search={{ tab: 'topics' }}
        aria-current={activeTab === 'topics' ? 'page' : undefined}
        className={cn(
          'rounded-md px-3 py-2 text-left text-sm font-medium text-muted-foreground transition-colors hover:text-foreground',
          activeTab === 'topics' && 'bg-muted text-foreground',
        )}
      >
        Topics
      </Link>
      <Link
        to="/settings/preferences"
        search={{ tab: 'regions' }}
        aria-current={activeTab === 'regions' ? 'page' : undefined}
        className={cn(
          'rounded-md px-3 py-2 text-left text-sm font-medium text-muted-foreground transition-colors hover:text-foreground',
          activeTab === 'regions' && 'bg-muted text-foreground',
        )}
      >
        Regions
      </Link>
      <Link
        to="/settings/preferences"
        search={{ tab: 'entities' }}
        aria-current={activeTab === 'entities' ? 'page' : undefined}
        className={cn(
          'rounded-md px-3 py-2 text-left text-sm font-medium text-muted-foreground transition-colors hover:text-foreground',
          activeTab === 'entities' && 'bg-muted text-foreground',
        )}
      >
        Entities
      </Link>
      <Link
        to="/settings/preferences"
        search={{ tab: 'newsletter' }}
        aria-current={activeTab === 'newsletter' ? 'page' : undefined}
        className={cn(
          'rounded-md px-3 py-2 text-left text-sm font-medium text-muted-foreground transition-colors hover:text-foreground',
          activeTab === 'newsletter' && 'bg-muted text-foreground',
        )}
      >
        Newsletter
      </Link>
    </nav>
  )
}
