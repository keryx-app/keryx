import { createFileRoute } from '@tanstack/react-router'

import { SignupForm } from '@/features/user/components/SignupForm'

export const Route = createFileRoute('/auth/signup')({ component: SignupPage })

function SignupPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-card p-6 shadow-sm">
        <h1 className="mb-6 text-center text-2xl font-bold text-foreground">
          Create an account
        </h1>
        <SignupForm />
      </div>
    </div>
  )
}
