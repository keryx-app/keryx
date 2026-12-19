import { Link } from '@tanstack/react-router'

import { cn } from '@/lib/utils'

export type SettingsTab =
  'topics' | 'regions' | 'entities' | 'feed' | 'newsletter'

const TABS: { tab: SettingsTab; label: string }[] = [
  { tab: 'topics', label: 'Topics' },
  { tab: 'regions', label: 'Regions' },
  { tab: 'entities', label: 'Entities' },
  { tab: 'feed', label: 'Feed' },
  { tab: 'newsletter', label: 'Newsletter' },
]

export type SettingsSidebarProps = {
  activeTab: SettingsTab
}

export const SettingsSidebar = ({ activeTab }: SettingsSidebarProps) => {
  return (
    // A wrapping row of tabs on small screens, a sidebar from md up.
    <nav
      className="flex flex-wrap gap-1 md:w-48 md:shrink-0 md:flex-col md:flex-nowrap"
      aria-label="Preferences sections"
    >
      {TABS.map(({ tab, label }) => (
        <Link
          key={tab}
          to="/settings/preferences"
          search={{ tab }}
          aria-current={activeTab === tab ? 'page' : undefined}
          className={cn(
            'rounded-md px-3 py-2 text-left text-sm font-medium text-muted-foreground transition-colors hover:text-foreground',
            activeTab === tab && 'bg-muted text-foreground',
          )}
        >
          {label}
        </Link>
      ))}
    </nav>
  )
}
