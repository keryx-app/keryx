import { createFileRoute } from '@tanstack/react-router'

import { LoginForm } from '#/features/user/components/LoginForm'

export const Route = createFileRoute('/auth/login')({ component: LoginPage })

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
