import { createFileRoute } from '@tanstack/react-router'

import { RequireAuth } from '@/features/user/components/RequireAuth'
import { OnboardingTopics } from '@/features/onboarding/components/OnboardingTopics'

export const Route = createFileRoute('/onboarding/topics')({
  component: OnboardingTopicsPage,
})

function OnboardingTopicsPage() {
  return (
    <RequireAuth skipOnboardingGate>
      <OnboardingTopics />
    </RequireAuth>
  )
}
