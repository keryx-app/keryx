import { Link, createFileRoute } from '@tanstack/react-router'
import { ArrowLeftIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { EntitySearch } from '@/features/entities/components/EntitySearch'
import { EntityRuleGroups } from '@/features/entities/components/EntityRuleGroups'
import { useEntityRules } from '@/features/entities/hooks/useEntityRules'
import { NewsletterPreferencesFields } from '@/features/newsletter/components/NewsletterPreferencesFields'
import { useNewsletterPreferences } from '@/features/newsletter/hooks/useNewsletterPreferences'
import { RegionPreferencesFields } from '@/features/regions/components/RegionPreferencesFields'
import { useRegionPreferences } from '@/features/regions/hooks/useRegionPreferences'
import { FeedSettingsFields } from '@/features/settings/components/FeedSettingsFields'
import { SettingsSidebar } from '@/features/settings/components/SettingsSidebar'
import type { SettingsTab } from '@/features/settings/components/SettingsSidebar'
import { TopicPreferenceGroups } from '@/features/tags/components/TopicPreferenceGroups'
import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'
import { RequireAuth } from '@/features/user/components/RequireAuth'

type PreferencesTab = SettingsTab

const TABS: PreferencesTab[] = [
  'topics',
  'regions',
  'entities',
  'feed',
  'newsletter',
]

const DESCRIPTIONS: Record<PreferencesTab, string> = {
  topics:
    'Choose what your feed shows. Muted topics are hidden and priority topics rank first.',
  regions:
    'Choose where you want more or fewer stories from, whatever the topic. Nothing is ever hidden.',
  entities:
    'The people, organisations and places you follow, see less of or muted. Changes apply straight away.',
  feed: 'Choose what your feed leaves out. Changes apply straight away.',
  newsletter: 'Get the top stories in your topics by email, daily or weekly.',
}

export const Route = createFileRoute('/settings/preferences')({
  validateSearch: (
    search: Record<string, unknown>,
  ): { tab: PreferencesTab } => ({
    tab: TABS.includes(search.tab as PreferencesTab)
      ? (search.tab as PreferencesTab)
      : 'topics',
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

// Composes the tags, regions, entities, newsletter and settings features; lives in the
// route so no feature has to import another.
function PreferencesPage({ activeTab }: { activeTab: PreferencesTab }) {
  const topicPreferences = useTopicPreferences({
    enabled: activeTab === 'topics',
  })
  const regionPreferences = useRegionPreferences({
    enabled: activeTab === 'regions',
  })

  const newsletterPreferences = useNewsletterPreferences({
    enabled: activeTab === 'newsletter',
  })

  const entityRules = useEntityRules({ enabled: activeTab === 'entities' })

  // The Entities and Feed tabs apply each change straight away, so they have
  // no Save/Discard. The topics hook has no dirty tracking, so its buttons stay
  // enabled.
  const editable =
    activeTab === 'topics'
      ? { ...topicPreferences, hasChanges: true }
      : activeTab === 'regions'
        ? { ...regionPreferences, hasChanges: regionPreferences.isDirty }
        : activeTab === 'newsletter'
          ? {
              ...newsletterPreferences,
              hasChanges: newsletterPreferences.isDirty,
            }
          : null

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:p-8">
      <Link
        to="/news"
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" />
        Back to news
      </Link>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold">Preferences</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {DESCRIPTIONS[activeTab]}
          </p>
        </div>
        {editable && (
          <div className="flex shrink-0 gap-2">
            <Button
              variant="outline"
              onClick={editable.resync}
              disabled={editable.isSaving || !editable.hasChanges}
            >
              Discard
            </Button>
            <Button
              onClick={() => editable.save()}
              disabled={editable.isSaving || !editable.hasChanges}
            >
              {editable.isSaving ? 'Saving…' : 'Save'}
            </Button>
          </div>
        )}
      </div>

      <div className="flex flex-col gap-6 md:flex-row md:gap-8">
        <SettingsSidebar activeTab={activeTab} />
        <div className="min-w-0 flex-1">
          {activeTab === 'topics' && (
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
          )}
          {activeTab === 'regions' && (
            <>
              <h2 className="text-xl font-semibold">Regions</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                Every setting applies only to what it names. A country covers
                stories about that country. An alliance covers stories where the
                alliance itself acts, never its member countries on their own.
              </p>
              <RegionPreferencesFields
                alliances={regionPreferences.alliances}
                areas={regionPreferences.areas}
                isLoading={regionPreferences.isLoading}
                onLevelChange={regionPreferences.setLevel}
              />
            </>
          )}
          {activeTab === 'entities' && (
            <>
              <h2 className="text-xl font-semibold">Entities</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                Search for an entity to follow it. Remove one to rank its
                stories normally again.
              </p>
              <EntitySearch />
              <EntityRuleGroups
                groups={entityRules.groups}
                isLoading={entityRules.isLoading}
                isError={entityRules.isError}
                onRetry={entityRules.retry}
                onRemove={entityRules.remove}
                removingId={entityRules.removingId}
                removeFailed={entityRules.removeFailed}
              />
            </>
          )}
          {activeTab === 'feed' && (
            <>
              <h2 className="text-xl font-semibold">Feed</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                Settings for what All news shows.
              </p>
              <FeedSettingsFields />
            </>
          )}
          {activeTab === 'newsletter' && (
            <>
              <h2 className="text-xl font-semibold">Newsletter</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                An AI summary of the top stories in the topics you follow. A
                daily newsletter covers the last 24 hours, a weekly one the past
                7 days.
              </p>
              <NewsletterPreferencesFields
                form={newsletterPreferences.form}
                isLoading={newsletterPreferences.isLoading}
                nextSend={newsletterPreferences.nextSend}
                hasUnsavedChanges={newsletterPreferences.isDirty}
              />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
