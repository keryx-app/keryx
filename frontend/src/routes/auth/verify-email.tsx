import { createFileRoute } from '@tanstack/react-router'

import { RequireAuth } from '@/features/user/components/RequireAuth'
import { VerifyEmailNotice } from '@/features/user/components/VerifyEmailNotice'

export const Route = createFileRoute('/auth/verify-email')({
  component: VerifyEmailPage,
})

function VerifyEmailPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-card p-6 shadow-sm">
        <RequireAuth skipVerificationGate skipOnboardingGate>
          <VerifyEmailNotice />
        </RequireAuth>
      </div>
    </div>
  )
}
