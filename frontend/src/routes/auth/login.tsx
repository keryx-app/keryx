import { createFileRoute } from '@tanstack/react-router'

import { LoginForm } from '#/features/user/components/LoginForm'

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
    <div className="flex min-h-screen items-center justify-center bg-gray-50 p-4">
      <div className="w-full max-w-sm rounded-lg border border-gray-200 bg-white p-6 shadow-sm">
        <h1 className="mb-6 text-center text-2xl font-bold text-gray-900">
          Log in
        </h1>
        <LoginForm />
      </div>
    </div>
  )
}
