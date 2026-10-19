import { createFileRoute, useNavigate } from '@tanstack/react-router'

import { OnboardingStepCard } from '@/features/onboarding/components/OnboardingStepCard'
import {
  TopicPreferencesFields,
  useTopicPreferences,
} from '@/features/tags/components/TopicPreferences'
import { RequireAuth } from '@/features/user/components/RequireAuth'

export const Route = createFileRoute('/onboarding/topics')({
  component: OnboardingTopicsRoute,
})

function OnboardingTopicsRoute() {
  return (
    <RequireAuth skipOnboardingGate>
      <OnboardingTopicsPage />
    </RequireAuth>
  )
}

// Step 1 of 2. "Save" and "Skip" both move on to the regions step; only that
// last step completes onboarding. Composes the onboarding and tags features;
// lives in the route so no feature has to import another.
function OnboardingTopicsPage() {
  const navigate = useNavigate()

  const next = () => {
    void navigate({ to: '/onboarding/regions' })
  }

  const { tags, isLoading, setPreference, save, isSaving } =
    useTopicPreferences({ enabled: true, onSaved: next })

  return (
    <OnboardingStepCard
      step={1}
      totalSteps={2}
      title="Choose your topics"
      description="Tell us what to prioritise or hide. Muted topics stay out of your feed; priority topics rise to the top. You can change this anytime from the Topics button."
      submitLabel="Save & continue"
      isSaving={isSaving}
      disabled={isSaving}
      onSkip={next}
      onSubmit={save}
    >
      <TopicPreferencesFields
        tags={tags}
        isLoading={isLoading}
        onPreferenceChange={setPreference}
      />
    </OnboardingStepCard>
  )
}
