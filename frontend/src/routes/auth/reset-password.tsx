import { createFileRoute } from '@tanstack/react-router'

import { ResetPasswordForm } from '@/features/user/components/ResetPasswordForm'

export const Route = createFileRoute('/auth/reset-password')({
  validateSearch: (search: Record<string, unknown>) => ({
    token: typeof search.token === 'string' ? search.token : '',
  }),
  component: ResetPasswordPage,
})

function ResetPasswordPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-card p-6 shadow-sm">
        <h1 className="mb-6 text-center text-2xl font-bold text-foreground">
          Set a new password
        </h1>
        <ResetPasswordForm />
      </div>
    </div>
  )
}
