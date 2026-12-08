import { Link, createFileRoute } from '@tanstack/react-router'

import { AuthLayout } from '@/features/user/components/AuthLayout'
import { LoginForm } from '@/features/user/components/LoginForm'

const isSafeRedirect = (value: unknown): value is string =>
  typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')

export const Route = createFileRoute('/auth/login')({
  validateSearch: (search: Record<string, unknown>) => ({
    next: isSafeRedirect(search.next) ? search.next : undefined,
  }),
  component: LoginPage,
})

function LoginPage() {
  return (
    <AuthLayout
      title="Log in"
      subtitle="Welcome back. Pick up where you left off."
      footer={
        <>
          New to Keryx?{' '}
          <Link
            to="/auth/signup"
            className="font-semibold text-foreground hover:underline"
          >
            Create an account
          </Link>
        </>
      }
    >
      <LoginForm />
    </AuthLayout>
  )
}
