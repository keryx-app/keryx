import { createFileRoute, useNavigate } from '@tanstack/react-router'

import { OnboardingStepCard } from '@/features/onboarding/components/OnboardingStepCard'
import { RegionPreferencesFields } from '@/features/regions/components/RegionPreferencesFields'
import { useRegionPreferences } from '@/features/regions/hooks/useRegionPreferences'
import { RequireAuth } from '@/features/user/components/RequireAuth'
import { useCompleteOnboardingMutation } from '@/features/user/api/mutations/useCompleteOnboardingMutation'

export const Route = createFileRoute('/onboarding/regions')({
  component: OnboardingRegionsRoute,
})

function OnboardingRegionsRoute() {
  // skipOnboardingGate: this step is part of onboarding, so a
  // not-yet-onboarded user must not be bounced back to /onboarding/topics.
  return (
    <RequireAuth skipOnboardingGate>
      <OnboardingRegionsPage />
    </RequireAuth>
  )
}

// Step 2 of 2, and the only step that completes onboarding. Composes the
// onboarding, regions and user features; lives in the route so no feature
// has to import another.
function OnboardingRegionsPage() {
  const navigate = useNavigate()

  const { mutate: completeOnboarding, isPending: isCompleting } =
    useCompleteOnboardingMutation({
      onSuccess: () => {
        void navigate({ to: '/news' })
      },
    })

  const { alliances, areas, isLoading, setLevel, save, isSaving } =
    useRegionPreferences({ onSaved: () => completeOnboarding() })

  return (
    <OnboardingStepCard
      step={2}
      totalSteps={2}
      title="Choose your regions"
      description="Tell us where you want more or fewer stories from, whatever the topic. Nothing is ever hidden. You can change this anytime from Preferences."
      submitLabel="Save & finish"
      isSaving={isSaving}
      disabled={isSaving || isCompleting}
      onSkip={() => completeOnboarding()}
      onSubmit={save}
      wide
    >
      <RegionPreferencesFields
        alliances={alliances}
        areas={areas}
        isLoading={isLoading}
        onLevelChange={setLevel}
      />
    </OnboardingStepCard>
  )
}
