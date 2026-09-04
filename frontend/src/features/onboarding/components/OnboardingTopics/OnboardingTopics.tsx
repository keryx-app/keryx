import { Button } from '@/components/ui/button'
import { TopicPreferencesFields } from '@/features/tags/components/TopicPreferences'

import { useOnboardingTopics } from './useOnboardingTopics'

export const OnboardingTopics = () => {
  const { tags, isLoading, setPreference, save, isSaving, skip, isSkipping } =
    useOnboardingTopics()

  const busy = isSaving || isSkipping

  return (
    <div className="flex flex-1 items-center justify-center p-4">
      <div className="w-full max-w-lg rounded-lg border border-border bg-card p-6 shadow-sm">
        <h1 className="mb-1 text-2xl font-bold text-foreground">
          Choose your topics
        </h1>
        <p className="mb-6 text-sm text-muted-foreground">
          Tell us what to prioritise or hide. Muted topics stay out of your
          feed; priority topics rise to the top. You can change this anytime
          from the Topics button.
        </p>

        <TopicPreferencesFields
          tags={tags}
          isLoading={isLoading}
          onPreferenceChange={setPreference}
        />

        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" onClick={() => skip()} disabled={busy}>
            Skip for now
          </Button>
          <Button onClick={() => save()} disabled={busy}>
            {isSaving ? 'Saving…' : 'Save & continue'}
          </Button>
        </div>
      </div>
    </div>
  )
}
