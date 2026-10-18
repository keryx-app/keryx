import { Link } from '@tanstack/react-router'
import { ArrowLeftIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { SettingsSidebar } from '@/features/settings/components/SettingsSidebar'
import { TopicPreferenceGroups } from '@/features/tags/components/TopicPreferenceGroups'
import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'

export type PreferencesPageProps = {
  activeTab: 'topics' | 'regions'
}

export const PreferencesPage = ({ activeTab }: PreferencesPageProps) => {
  const { tags, isLoading, setPreference, save, isSaving, resync } =
    useTopicPreferences({ enabled: activeTab === 'topics' })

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
            Choose what your feed shows. Muted topics are hidden and priority
            topics rank first.
          </p>
        </div>
        {activeTab === 'topics' && (
          <div className="flex shrink-0 gap-2">
            <Button variant="outline" onClick={resync} disabled={isSaving}>
              Discard
            </Button>
            <Button onClick={() => save()} disabled={isSaving}>
              {isSaving ? 'Saving…' : 'Save'}
            </Button>
          </div>
        )}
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
                tags={tags}
                isLoading={isLoading}
                onPreferenceChange={setPreference}
              />
            </>
          ) : (
            <>
              <h2 className="text-xl font-semibold">Regions</h2>
              <p className="mt-1 mb-6 text-sm text-muted-foreground">
                Coming soon.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
