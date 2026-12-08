import { Link, createFileRoute } from '@tanstack/react-router'

import { AuthLayout } from '@/features/user/components/AuthLayout'
import { SignupForm } from '@/features/user/components/SignupForm'

export const Route = createFileRoute('/auth/signup')({ component: SignupPage })

function SignupPage() {
  return (
    <AuthLayout
      title="Create an account"
      subtitle="It's free to read."
      footer={
        <>
          Already have an account?{' '}
          <Link
            to="/auth/login"
            search={{ next: undefined }}
            className="font-semibold text-foreground hover:underline"
          >
            Log in
          </Link>
        </>
      }
    >
      <SignupForm />
    </AuthLayout>
  )
}
