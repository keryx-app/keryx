import { createFileRoute } from '@tanstack/react-router'

import { PreferencesPage } from '@/features/settings/components/PreferencesPage'
import { RequireAuth } from '@/features/user/components/RequireAuth'

export const Route = createFileRoute('/settings/preferences')({
  validateSearch: (
    search: Record<string, unknown>,
  ): { tab: 'topics' | 'regions' } => ({
    tab: search.tab === 'regions' ? 'regions' : 'topics',
  }),
  component: SettingsPreferencesRoute,
})

function SettingsPreferencesRoute() {
  const { tab } = Route.useSearch()
  return (
    <RequireAuth>
      <PreferencesPage activeTab={tab} />
    </RequireAuth>
  )
}
