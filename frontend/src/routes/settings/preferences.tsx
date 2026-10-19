import { Link, createFileRoute } from '@tanstack/react-router'
import { ArrowLeftIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { AllianceList } from '@/features/regions/components/AllianceList'
import { CountriesByArea } from '@/features/regions/components/CountriesByArea'
import { useRegionPreferences } from '@/features/regions/hooks/useRegionPreferences'
import { SettingsSidebar } from '@/features/settings/components/SettingsSidebar'
import { TopicPreferenceGroups } from '@/features/tags/components/TopicPreferenceGroups'
import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'
import { RequireAuth } from '@/features/user/components/RequireAuth'

type PreferencesTab = 'topics' | 'regions'

export const Route = createFileRoute('/settings/preferences')({
  validateSearch: (
    search: Record<string, unknown>,
  ): { tab: PreferencesTab } => ({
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

// Composes the tags, regions and settings features; lives in the route so
// no feature has to import another.
function PreferencesPage({ activeTab }: { activeTab: PreferencesTab }) {
  const topicPreferences = useTopicPreferences({
    enabled: activeTab === 'topics',
  })
  const regionPreferences = useRegionPreferences({
    enabled: activeTab === 'regions',
  })

  const { save, resync, isSaving } =
    activeTab === 'topics' ? topicPreferences : regionPreferences
  // The topics hook has no dirty tracking, so its buttons stay enabled.
  const hasChanges = activeTab === 'topics' || regionPreferences.isDirty

  return (
    <div className="mx-auto max-w-6xl p-8">
      <Link
        to="/news"
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" />
        Back to news
      </Link>

      <div className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold">Preferences</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {activeTab === 'topics'
              ? 'Choose what your feed shows. Muted topics are hidden and priority topics rank first.'
              : 'Choose where you want more or fewer stories from, whatever the topic. Nothing is ever hidden.'}
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <Button
            variant="outline"
            onClick={resync}
            disabled={isSaving || !hasChanges}
          >
            Discard
          </Button>
          <Button onClick={() => save()} disabled={isSaving || !hasChanges}>
            {isSaving ? 'Saving…' : 'Save'}
          </Button>
        </div>
      </div>

      <div className="flex gap-8">
        <SettingsSidebar activeTab={activeTab} />
        <div className="min-w-0 flex-1">
          {activeTab === 'topics' ? (
            <>
              <h2 className="text-xl font-semibold">Topics</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                Choose how each topic appears in your feed. Muted topics are
                hidden, priority topics are highlighted.
              </p>
              <TopicPreferenceGroups
                tags={topicPreferences.tags}
                isLoading={topicPreferences.isLoading}
                onPreferenceChange={topicPreferences.setPreference}
              />
            </>
          ) : (
            <>
              <h2 className="text-xl font-semibold">Regions</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                Every setting applies only to what it names. A country covers
                stories about that country. An alliance covers stories where the
                alliance itself acts, never its member countries on their own.
              </p>
              {regionPreferences.isLoading ? (
                <p className="text-sm text-muted-foreground">
                  Loading regions…
                </p>
              ) : (
                <div className="flex flex-col gap-6">
                  <AllianceList
                    alliances={regionPreferences.alliances}
                    onLevelChange={regionPreferences.setLevel}
                  />
                  <CountriesByArea
                    areas={regionPreferences.areas}
                    onLevelChange={regionPreferences.setLevel}
                  />
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
