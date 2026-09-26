import { createFileRoute } from '@tanstack/react-router'

import { ForgotPasswordForm } from '@/features/user/components/ForgotPasswordForm'

export const Route = createFileRoute('/auth/forgot-password')({
  component: ForgotPasswordPage,
})

function ForgotPasswordPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-card p-6 shadow-sm">
        <h1 className="mb-6 text-center text-2xl font-bold text-foreground">
          Reset your password
        </h1>
        <ForgotPasswordForm />
      </div>
    </div>
  )
}
